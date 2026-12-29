"""OS1 (1 December 2026): the plan as Apache Ossie YAML, and Ossie YAML as declared candidates for the plan.

Apache Ossie (incubating), formerly Open Semantic Interchange (OSI), is an open YAML/JSON specification for semantic
models: datasets with keys and fields, relationships between them, and metrics. Fabric's semantic views (preview) are
based on it; semantic_view.py writes Fabric's flavour through this module's writer.

Format followed: github.com/apache/ossie at commit 7504e1899cad5af2910cf319a327f6b382bd2f36 (1 December 2026):
`core-spec/spec.md` ("Apache Ossie - Core Metadata Specification", version 0.3.0.dev0, a DRAFT: "schema may change
before 0.3.0 is released"), `core-spec/ossie-schema.json` (kept unmodified as tests/fixtures/ossie/ossie-schema.json, the
schema the tests validate every export against), `core-spec/expression_language.md` (identifiers) and
`docs/spec_changes.md`. The only released version is 0.1.1; 0.2.0.dev0, which Fabric's semantic views declare, was a
development label that 0.3.0.dev0 replaced ("there will be no 0.2.0 release"). What is used, and nothing beyond it:

- one model per document at the root: `version`, `name`, `datasets` (required), `description`, `relationships`,
  `metrics`, `nonportable_extensions`;
- a dataset: `name`, `source`, `primary_key`, `unique_keys`, `description`, `fields`, `metrics`,
  `nonportable_extensions`. Keys, relationships and metrics name *fields*, not source columns ("A dataset that declares
  no fields exposes nothing to keys, relationships, or model-scoped metrics"), so every column the export uses is a field
  whose `expression.sql` is the column;
- a relationship: `name`, `from`, `to`, `from_columns`, `to_columns` (the same number of fields, composite allowed),
  `cardinality` (`ManyToOne`, the default, `OneToMany`, `OneToOne`; many-to-many is not supported);
- a metric: `name`, `expression` with `sql` in OSSIE_SQL_2026 and `nonportable_dialects` for other dialects (DAX),
  `description`, `datatype`;
- `nonportable_extensions`: `vendor_name` and an object `data`, "vendor-specific state for a round trip". Krusgraph's
  rule and validate_plan's counts go there under the vendor name KRUSGRAPH, and as YAML comments. No core semantics
  depend on them, as the spec requires.

Export (`export`): every table of the plan as a dataset, its key as `primary_key`, every column as a field (columns named
like personal data only with show_personal_data), every key join of the plan as a relationship, composite ones too (SAP's
MANDT+VBELN), and the row count of each fact table as a dataset-scoped metric (`COUNT(*)`, with DAX's COUNTROWS as a
non-portable dialect). With validate_plan's counts, a key the rows show is not unique is not written as a key, and a
relationship onto it is listed, not written (it would be many-to-many). A relationship that is not an equality join
(SAP's filtered or date-valid joins) cannot be written in Ossie and is listed under `not_exported`.

Import (`read`, `candidates`, `plan`): the BL42/CSN pattern. A document from another tool is a declaration, not
evidence: its keys go into the plan as keys and its relationships as confirmed links with the rule "Ossie YAML", and
validate_plan counts them against the rows like any other. Datasets map to the schema's tables by their `source` (its
last part) or name; fields map to columns when their expression is a column. Whatever is not understood or not applied
is listed (`unknown`, `not_applied`, `read_not_applied`), never dropped silently. Fabric's 0.2.0.dev0 flavour (no
fields, relationships on columns, `dialects`, `custom_extensions`) and the 0.1.1 `semantic_model` wrapper are read too,
with a note.

    export(plan, validation=None, ...)   -> {"parts": {path: yaml}, "summary", "not_exported", "personal_data", ...}
    read(path | str | bytes | dict)      -> {"doc", "version", "notes"}
    candidates(schema, doc, prefix)      -> the report: keys, links, not applied, unknown, unmatched (plan-ready)
    plan(schema, doc, prefix, ...)       -> (plan, report): infer.plan with the declared keys and links first
    python -m fabric_backend.ossie export|import ...

Krusgraph writes and reads Ossie YAML (0.3.0.dev0 at the commit above), tested against that commit's JSON schema on
synthetic samples; it is not certified by, or affiliated with, the Apache Software Foundation.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

VERSION = "0.3.0.dev0"
SPEC_COMMIT = "7504e1899cad5af2910cf319a327f6b382bd2f36"
SPEC_READ = f"github.com/apache/ossie at commit {SPEC_COMMIT[:7]} (core-spec/spec.md, ossie-schema.json), read 1 December 2026"
SPEC_URL = f"https://github.com/apache/ossie/blob/{SPEC_COMMIT}/core-spec/spec.md"
VENDOR = "KRUSGRAPH"
RULE = "Ossie YAML"
PROVENANCE = "declared by an Ossie document, not counted"
READS = ("0.3.0.dev0", "0.2.0.dev0", "0.1.1", "0.1.0")

# --------------------------------------------------------------------------------------------------------------------
# the one YAML writer (Fabric's flavour in semantic_view.py writes through it too)

_PLAIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*\Z")
_RESERVED = {"yes", "no", "true", "false", "null", "on", "off", "y", "n"}


class Raw(str):
    """A scalar written as it is (a version such as 0.3.0.dev0)."""


class Q(str):
    """A scalar always written double-quoted (an expression)."""


def y(value) -> str:
    """A YAML scalar: bare when it is a plain identifier, otherwise a double-quoted string (JSON's escaping is valid in
    YAML's double-quoted style). Numbers, booleans and null as YAML writes them."""
    if isinstance(value, Raw):
        return str(value)
    if isinstance(value, Q):
        return json.dumps(str(value), ensure_ascii=False)
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    s = str(value)
    if _PLAIN.match(s) and s.lower() not in _RESERVED:
        return s
    return json.dumps(s, ensure_ascii=False)


def comment(text: str) -> str:
    return "# " + " ".join(str(text).split())


def _comments(node, pad: str) -> list[str]:
    c = node.get("#") if isinstance(node, dict) else None
    if not c:
        return []
    return [pad + comment(x) for x in ([c] if isinstance(c, str) else c)]


def _block(key: str, value, pad: str) -> list[str]:
    if isinstance(value, dict):
        body = {k: v for k, v in value.items() if k != "#"}
        if not body:
            return [f"{pad}{key}: {{}}"]
        return [f"{pad}{key}:"] + _mapping(body, pad + "  ")
    if isinstance(value, (list, tuple)):
        if not value:
            return [f"{pad}{key}: []"]
        return [f"{pad}{key}:"] + _sequence(value, pad + "  ")
    return [f"{pad}{key}: {y(value)}"]


def _mapping(m: dict, pad: str) -> list[str]:
    out = []
    for k, v in m.items():
        if k != "#":
            out += _block(k, v, pad)
    return out


def _sequence(items, pad: str) -> list[str]:
    out = []
    for it in items:
        if isinstance(it, dict):
            out += _comments(it, pad)
            body = _mapping(it, pad + "  ")
            out.append(pad + "- " + body[0][len(pad) + 2:])
            out += body[1:]
        elif isinstance(it, (list, tuple)):
            body = _sequence(it, pad + "  ")
            out.append(pad + "- " + body[0][len(pad) + 2:])
            out += body[1:]
        else:
            out.append(f"{pad}- {y(it)}")
    return out


def dump(doc: dict) -> str:
    """The document as block-style YAML, indented by two, every sequence indented under its key. A mapping's "#" entry
    (a string or a list of them) is written as comment lines before it: before the document, or before a list item's
    "- ". Empty keys are the caller's to leave out."""
    return "\n".join(_comments(doc, "") + _mapping(doc, "")) + "\n"


# --------------------------------------------------------------------------------------------------------------------
# what the Fabric flavour and the Ossie export share


def dataset_names(tables) -> dict[str, str]:
    """table -> dataset name: the table's name; a second table whose name differs only by case gets a suffix, because
    names resolve without case (Ossie's identifiers, Fabric's generated model)."""
    out: dict[str, str] = {}
    taken: set[str] = set()
    for name in tables:
        n, i = name, 2
        while n.lower() in taken:
            n, i = f"{name}_{i}", i + 1
        taken.add(n.lower())
        out[name] = n
    return out


def counts_text(e: dict | None) -> str:
    """validate_plan's counts of one link (graphs.link_counts), counts only, never a row value."""
    if not e or e.get("rows_with_value") is None:
        return "not counted by validate_plan" if not e else f"validate_plan: {e.get('state')}"
    return (f"validate_plan counted {e['rows_with_value']} rows with a value, {e['matched']} matched, "
            f"{e['orphans']} orphans ({e['state']})")


def counts_data(e: dict | None) -> dict:
    """The same counts as extension data: numbers only."""
    if not e:
        return {"state": "not_counted"}
    return {k: e.get(k) for k in ("state", "rows_with_value", "matched", "orphans")}


def relationship_comment(rule: str, counts: dict | None, via: str = "") -> str:
    return f"rule {rule}; {via}{counts_text(counts)}"


def relationship_name(source_ds: str, target_ds: str, source_cols, taken: set[str]) -> str:
    """<from>_to_<to>; a second one between the same datasets takes its columns into the name, then a number."""
    name = f"{source_ds}_to_{target_ds}"
    if name.lower() in taken:
        name = f"{source_ds}_{'_'.join(source_cols)}_to_{target_ds}"
    base, i = name, 2
    while name.lower() in taken:
        name, i = f"{base}_{i}", i + 1
    taken.add(name.lower())
    return name


def dataset_description(table: str, schema: str, role: str, key: list[str], rule: str, silver_source: str | None = None,
                        key_column: str | None = None) -> str:
    """A dataset's description: the table, its role in the plan's graph and its key with the rule."""
    if silver_source:
        desc = f"Silver table {silver_source}, written by the silver step from {schema}.{table}; its role in the plan's graph: {role}."
    else:
        desc = f"Table {schema}.{table}; its role in the plan's graph: {role}."
    if key:
        desc += (f" Key: {key_column}, combining {' + '.join(key)} (rule {rule})." if key_column else f" Key: {' + '.join(key)} (rule {rule}).")
    return desc


def row_count_metrics(plan, chosen, role_of: dict, single_rels) -> list[dict]:
    """The row count of each fact table, as semantic_model.suggested_measures gives it, and nothing else: sums are left
    out (an amount at the level of a header repeats on its lines)."""
    from . import semantic_model as _sm
    ref_cols = {(r.source, r.source_cols[0].lower()) for r in single_rels}
    return [m for m in _sm.suggested_measures(plan, chosen, role_of, ref_cols) if m["column"] is None]


def _live_counts(plan, measures: list[dict], active) -> dict[str, dict]:
    """DRAFTSUM1, with KRUSGRAPH_TRUE_TOTALS: {table: {dax, sql, said}} of a row count that leaves deleted rows out. DAX is
    gold_totals.measures' (a deleted document over an active relationship too); SQL reads the table's own mark only, and
    `said` names what the metric still counts."""
    from . import draft_totals as _draft, gold_totals as _totals
    if not _draft.on():
        return {}
    out = {}
    for m in _totals.measures(plan, measures, active)[0]:
        rs = _draft.rules(plan, m["table"])
        own = [r for r in rs if r["kind"] == "deleted"]
        sql = None
        if own:
            x = sql_identifier(own[0]["column"])
            sql = f"SUM(CASE WHEN {_totals._set_sql(x, own[0]['type'])} THEN 0 ELSE 1 END)"
        dax = m["expression"] if "FILTER(" in m["expression"] else None
        read = {r["table"] for r in rs if r["kind"] == "document" and dax and "RELATED(" in dax and r["column"]}
        still = [f"a row whose {r['table']} is missing" + (" or deleted" if r["column"] and r["table"] not in read else "")
                 for r in rs if r["kind"] == "document"] + ["the rows of every SAP client in the table" for r in rs if r["kind"] == "client"]
        said = (", without the rows marked deleted in the source" if dax or sql else "") + (f"; it counts {' and '.join(still)}" if still else "")
        if said:
            out[m["table"]] = {"dax": dax, "sql": sql, "said": said}
    return out


def live_dax(live: dict, table: str, dataset: str) -> str:
    """COUNTROWS of the dataset, or the live count with the table's name as the dataset writes it."""
    from . import semantic_model as _sm
    got = (live.get(table) or {}).get("dax")
    return got.replace(_sm._dax_table(table), _sm._dax_table(dataset)) if got else f"COUNTROWS({_sm._dax_table(dataset)})"


METRICS_NOTE = ("Only the row count of each fact table, as the semantic model draft suggests it. Sums are left out: an amount at "
                "the level of a header repeats on its lines, and the semantic model draft decides those level by level.")

# --------------------------------------------------------------------------------------------------------------------
# export


_SQL_RESERVED = {
    "all", "and", "any", "as", "asc", "between", "by", "case", "cast", "count", "cross", "current", "date", "default",
    "desc", "distinct", "else", "end", "except", "exists", "false", "filter", "from", "full", "group", "having", "in",
    "inner", "intersect", "interval", "is", "join", "left", "like", "limit", "not", "null", "of", "on", "or", "order",
    "outer", "over", "partition", "right", "rows", "select", "some", "table", "then", "time", "timestamp", "to", "true",
    "union", "user", "using", "value", "values", "when", "where", "window", "with", "year", "month", "day", "source",
}
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")


def sql_identifier(column: str) -> str:
    """A column as an OSSIE_SQL_2026 identifier: bare when it is a regular identifier and no keyword, otherwise quoted
    with ANSI double quotes (exact case), as expression_language.md says."""
    if _IDENT.match(column) and column.lower() not in _SQL_RESERVED:
        return column
    return '"' + column.replace('"', '""') + '"'


def datatype(sql_type: str) -> str | None:
    """A column's SQL type as an Ossie DataType, only where the mapping is plain; None leaves `datatype` out (the spec:
    "Omit datatype when the type is unknown"). A bare timestamp is left out: engines differ on whether it has a zone."""
    t = re.sub(r"\(.*$", "", (sql_type or "").strip().lower())
    if t in ("int", "integer", "bigint", "smallint", "tinyint", "long", "short", "byte", "int64", "int32"):
        return "Integer"
    if t in ("decimal", "numeric", "money", "smallmoney", "number"):
        return "Decimal"
    if t in ("float", "real", "double", "double precision"):
        return "Float"
    if t in ("bit", "bool", "boolean"):
        return "Boolean"
    if t == "date":
        return "Date"
    if t == "time":
        return "Time"
    if t in ("datetime", "datetime2", "smalldatetime", "timestamp_ntz"):
        return "DateTime"
    if t in ("datetimeoffset", "timestamp_tz", "timestamp with time zone"):
        return "DateTimeTz"
    if t in ("char", "nchar", "varchar", "nvarchar", "string", "text", "ntext", "uniqueidentifier"):
        return "String"
    return None


def file_path(name: str) -> str:
    return f"{name}.ossie.yaml"


def export(plan, validation: dict | None = None, name: str = "semantic_model", tables: list[str] | None = None,
           show_personal_data: bool = False, info: dict | None = None) -> dict:
    """The plan as one vendor-neutral Ossie document. Returns {"parts": {path: yaml}, "summary", "not_exported",
    "not_unique", "personal_data", "limits", "written": False}. `validation` (evidence.validate's answer) adds the counts
    to each relationship and key, and keeps a key the rows show is not unique out of the document. Nothing is sent or
    written anywhere."""
    from . import graphs
    from . import privacy as _privacy
    from . import semantic_model as _sm
    if not name or not str(name).strip():
        raise ValueError("the model needs a name")
    info = info or {}
    wanted = {t.lower() for t in tables} if tables else None
    chosen = [t for t in plan.schema if not wanted or t.name.lower() in wanted]
    names = {t.name for t in chosen}
    schema = info.get("schema") or plan.schema.schema or "dbo"
    dataset = dataset_names([t.name for t in chosen])
    dup = _sm.keys_not_unique(plan, validation)
    counted = graphs.link_counts(plan, validation)
    verdicts = {k.get("table"): k for k in (validation or {}).get("keys", [])}
    analysis = graphs.analyze(plan, validation)
    role_of = {t: r["role"] for t, r in analysis["roles"].items()}
    flagged = _privacy.personal_columns(plan.schema, sorted(names))
    personal = set() if show_personal_data else {(t, c.lower()) for t, c in flagged}

    def hidden(table: str, cols) -> list[str]:
        return [c for c in cols if (table, c.lower()) in personal]

    not_exported: list[dict] = []
    datasets: list[dict] = []
    has_key: dict[str, list[str]] = {}
    uniques: dict[str, list[list[str]]] = {}
    fields_of: dict[str, set[str]] = {}
    for t in chosen:
        key, krule = plan.keys.get(t.name, ([], ""))
        fields = []
        for c in t.columns:
            if (t.name, c.name.lower()) in personal:
                continue
            f = {"name": c.name, "expression": {"sql": sql_identifier(c.name)}}
            dt = datatype(c.data_type)
            if dt:
                f["datatype"] = dt
            fields.append(f)
        fields_of[t.name] = {f["name"].lower() for f in fields}
        ext = {"table_role": role_of.get(t.name, "other")}
        if key:
            ext["key_rule"] = krule
            v = verdicts.get(t.name)
            ext["key_counted"] = str(v.get("verdict")) if v and v.get("verdict") else "not counted by validate_plan"
        d = {"name": dataset[t.name], "source": f"{schema}.{t.name}",
             "description": dataset_description(t.name, schema, role_of.get(t.name, "other"), key if t.name not in dup else [], krule)}
        if key and t.name in dup:
            not_exported.append({"key": f"{t.name}.{'+'.join(key)}", "rule": krule,
                                 "why": _sm.not_unique_why(t.name, dup[t.name]) + "; an Ossie primary_key says the rows are unique"})
        elif key and hidden(t.name, key):
            not_exported.append({"key": f"{t.name}.{'+'.join(key)}", "rule": krule,
                                 "why": "a key column is named like personal data; show_personal_data=true writes it"})
        elif key:
            d["primary_key"] = list(key)
            has_key[t.name] = list(key)
        d["fields"] = fields
        d["#ext"] = ext
        datasets.append(d)

    # relationships: every key join of the plan among the chosen tables, composite ones too
    rel_names: set[str] = set()
    rels: list[dict] = []
    out_rels: list[dict] = []
    not_unique: list[dict] = []
    for r in plan.relationships:
        if r.source not in names or r.target not in names:
            continue
        link = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}"
        e = counted.get(r.key)
        if r.target in dup:
            not_unique.append({"relationship": link, "rule": r.rule, "counts": counts_text(e),
                               "why": _sm.not_unique_why(r.target, dup[r.target]) + "; Ossie does not support many-to-many"})
            continue
        gone = hidden(r.source, r.source_cols) + hidden(r.target, r.target_cols)
        if gone:
            not_exported.append({"relationship": link, "rule": r.rule,
                                 "why": f"{', '.join(gone)} is named like personal data; show_personal_data=true writes it"})
            continue
        rels.append(_relationship(r, dataset, rel_names, e))
        out_rels.append({"name": rels[-1]["name"], "from": r.source, "columns": list(r.source_cols), "to": r.target,
                         "to_columns": list(r.target_cols), "rule": r.rule, **counts_data(e)})
    for r in getattr(plan, "extended", []) or []:
        if r.source not in names or r.target not in names:
            continue
        link = f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}"
        if r.kind == "valid_on" or r.where:
            not_exported.append({"relationship": link, "rule": r.rule, "kind": r.kind,
                                 "why": "Ossie relationships are equality joins only; this one also needs "
                                        + ("a date inside a validity period" if r.kind == "valid_on" else "a filter on the rows")})
            continue
        gone = hidden(r.source, r.source_cols) + hidden(r.target, r.target_cols)
        if gone:
            not_exported.append({"relationship": link, "rule": r.rule,
                                 "why": f"{', '.join(gone)} is named like personal data; show_personal_data=true writes it"})
            continue
        if [c.lower() for c in r.target_cols] != [c.lower() for c in has_key.get(r.target, [])]:
            uniques.setdefault(r.target, [])
            if [c.lower() for c in r.target_cols] not in [[c.lower() for c in u] for u in uniques[r.target]]:
                uniques[r.target].append(list(r.target_cols))
        x = _relationship(r, dataset, rel_names, None, extended=True)
        rels.append(x)
        out_rels.append({"name": x["name"], "from": r.source, "columns": list(r.source_cols), "to": r.target,
                         "to_columns": list(r.target_cols), "rule": r.rule, "state": "not_counted", "kind": r.kind})

    # metrics: the row count of each fact table, on its dataset
    single = [r for r in plan.relationships if r.source in names and r.target in names and len(r.source_cols) == 1]
    measures = row_count_metrics(plan, chosen, role_of, single)
    by_table: dict[str, list[dict]] = {}
    metric_list = []
    live = _live_counts(plan, measures, single)                        # DRAFTSUM1: {} with KRUSGRAPH_TRUE_TOTALS off
    for m in measures:
        if m["name"].lower() in fields_of.get(m["table"], set()):
            not_exported.append({"metric": m["name"], "why": f"{m['table']} has a column of that name; fields and metrics share one namespace"})
            continue
        ds = dataset[m["table"]]
        by_table.setdefault(m["table"], []).append({
            "name": m["name"], "expression": {"sql": live.get(m["table"], {}).get("sql") or "COUNT(*)",
                                              "nonportable_dialects": [{"dialect": "DAX", "expression": live_dax(live, m["table"], ds)}]},
            "description": f"The number of rows in {ds}{live.get(m['table'], {}).get('said', '')}.", "datatype": "Integer"})
        metric_list.append({"dataset": ds, "name": m["name"], "sql": live.get(m["table"], {}).get("sql") or "COUNT(*)", "why": m["why"]})

    out_datasets = []
    for t, d in zip(chosen, datasets):
        ext = d.pop("#ext")
        if uniques.get(t.name):
            d["unique_keys"] = uniques[t.name]
        order = ("name", "source", "primary_key", "unique_keys", "description", "fields")
        d = {k: d[k] for k in order if k in d}
        if by_table.get(t.name):
            d["metrics"] = by_table[t.name]
        d["nonportable_extensions"] = [{"vendor_name": VENDOR, "data": ext}]
        cols = sorted(c for (tt, c) in flagged if tt == t.name and (tt, c.lower()) in personal)
        if cols:
            d["#"] = (f"{t.name}: columns named like personal data are not fields here ({', '.join(cols)}); "
                      "show_personal_data=true writes them.")
        out_datasets.append(d)

    doc = {"#": [f"Drafted by Krusgraph from the plan; nothing was sent or written anywhere.",
                 f"Format: Apache Ossie {VERSION} (a draft version), {SPEC_READ}.",
                 "Keys and relationships carry Krusgraph's rule and validate_plan's counts as comments and under "
                 f"nonportable_extensions ({VENDOR}); no core meaning depends on them."],
           "version": Raw(VERSION), "name": name,
           "description": f"Tables of {schema} with the keys and relationships Krusgraph inferred"
                          + (" and counted against the rows" if validation else "") + "; drafted from the plan.",
           "datasets": out_datasets}
    if rels:
        doc["relationships"] = rels
    doc["nonportable_extensions"] = [{"vendor_name": VENDOR, "data": {
        "drafted_by": "Krusgraph", "counted": bool(validation), "source": f"{info.get('item_kind') or 'source'} "
        f"{info.get('item_name') or ''}".strip() + f", schema {schema}"}}]
    text = dump(doc)
    personal_list = [{"table": t, "column": c, "rule": f["rule"], "what": f["what"]} for (t, c), f in sorted(flagged.items())]
    return {
        "model": name,
        "parts": {file_path(name): text},
        "summary": {"version": VERSION, "datasets": len(out_datasets), "keys": len(has_key), "relationships": len(rels),
                    "composite_relationships": sum(1 for x in out_rels if len(x["columns"]) > 1),
                    "metrics": len(metric_list), "not_exported": len(not_exported), "not_unique": len(not_unique),
                    "counted": bool(validation), "relationships_list": out_rels, "metrics_list": metric_list},
        "not_exported": not_exported,
        "not_unique": not_unique,
        "personal_data": {"columns": personal_list, "shown": bool(show_personal_data),
                          "note": ("Columns named like personal data are left out of the fields, and keys and relationships on them "
                                   "are listed under not_exported, unless show_personal_data=true." if personal_list and not show_personal_data
                                   else "No column is named like personal data." if not personal_list else "Shown: show_personal_data=true.")},
        "metrics_note": METRICS_NOTE,
        "spec": {"version": VERSION, "read": SPEC_READ, "url": SPEC_URL,
                 "note": "0.3.0.dev0 is Ossie's unreleased development version and may change; the only release is 0.1.1."},
        "written": False,
    }


def _relationship(r, dataset: dict, taken: set[str], counts: dict | None, extended: bool = False) -> dict:
    name = relationship_name(dataset[r.source], dataset[r.target], r.source_cols, taken)
    data = {"rule": r.rule, **counts_data(counts)}
    if r.note:
        data["note"] = " ".join(r.note.split())
    via = ""
    if extended:
        data["joins_on"] = "a unique column set of the target that is not its key"
        via = "onto a unique key that is not the table's key; "
    out = {"#": relationship_comment(r.rule, counts, via), "name": name, "from": dataset[r.source], "to": dataset[r.target],
           "from_columns": list(r.source_cols), "to_columns": list(r.target_cols)}
    if extended and getattr(r, "cardinality", "") == "one-to-one":
        out["cardinality"] = "OneToOne"
    out["nonportable_extensions"] = [{"vendor_name": VENDOR, "data": data}]
    return out


# --------------------------------------------------------------------------------------------------------------------
# import


_KNOWN = {
    "root": {"version", "name", "description", "ai_context", "datasets", "relationships", "metrics", "nonportable_extensions"},
    "dataset": {"name", "source", "primary_key", "unique_keys", "description", "ai_context", "fields", "metrics",
                "nonportable_extensions"},
    "field": {"name", "expression", "dimension", "label", "description", "datatype", "ai_context", "nonportable_extensions"},
    "relationship": {"name", "from", "to", "from_columns", "to_columns", "cardinality", "ai_context", "nonportable_extensions"},
    "metric": {"name", "expression", "description", "datatype", "ai_context", "nonportable_extensions"},
    "expression": {"sql", "nonportable_dialects"},
}
_OLD = {"custom_extensions": "nonportable_extensions", "dialects": "nonportable_dialects"}   # 0.2.0.dev0 and 0.1.x names


def read(source) -> dict:
    """An Ossie document: a path, YAML or JSON text, bytes, or an already parsed dict. Returns {"doc", "version",
    "notes", "file"}. The 0.1.x `semantic_model` wrapper with one model is unwrapped (with several, the first is not
    chosen silently: it is refused). YAML needs PyYAML; JSON needs nothing. A URL is refused: nothing is fetched."""
    notes: list[str] = []
    name = ""
    if isinstance(source, dict):
        doc = source
    else:
        if isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and len(source) < 4096
                                        and not source.lstrip().startswith(("{", "version", "#"))):
            if re.match(r"^[a-z]+://", str(source)):
                raise ValueError("a URL is not read: download the file and give its path")
            p = Path(source)
            name = p.name
            source = p.read_bytes()
        text = source.decode("utf-8-sig") if isinstance(source, bytes) else str(source)
        doc = _parse(text)
    if not isinstance(doc, dict):
        raise ValueError("an Ossie document is one mapping at the root")
    if "semantic_model" in doc and "datasets" not in doc:
        models = doc["semantic_model"]
        models = models if isinstance(models, list) else [models]
        if len(models) != 1:
            raise ValueError(f"the document wraps {len(models)} models in semantic_model; split it into one document per model "
                             "(the spec: never select only the first)")
        inner = dict(models[0])
        inner.setdefault("version", doc.get("version"))
        dropped = sorted(k for k in doc if k not in ("semantic_model", "version"))
        notes.append("the semantic_model wrapper (0.1.x shape) was unwrapped" + (f"; root keys not read: {', '.join(dropped)}" if dropped else ""))
        doc = inner
    version = str(doc.get("version") or "")
    if version not in READS:
        notes.append(f"version {version or '(none)'} is not one this reader was written for ({', '.join(READS)}); read as {VERSION}")
    if version == "0.2.0.dev0":
        notes.append("0.2.0.dev0 is the development label Fabric's semantic views declare; 0.3.0.dev0 replaced it")
    return {"doc": doc, "version": version, "notes": notes, "file": name}


def _parse(text: str):
    s = text.lstrip()
    if s.startswith("{"):
        return json.loads(text)
    try:
        import yaml
    except ImportError as e:                                   # the image has no YAML parser; the test extra has one
        raise ValueError("reading YAML needs PyYAML (pip install pyyaml); a JSON document is read without it") from e
    return yaml.safe_load(text)


def _ident(sql: str) -> tuple[str, bool] | None:
    """A field expression that is one column: (column, quoted), else None."""
    s = str(sql or "").strip()
    if _IDENT.match(s):
        return s, False
    m = re.match(r'^"((?:[^"]|"")+)"$', s)
    if m:
        return m.group(1).replace('""', '"'), True
    m = re.match(r"^(?:\[([^\]]+)\]|`([^`]+)`)$", s)               # T-SQL or Spark quoting, read as quoted
    if m:
        return (m.group(1) or m.group(2)), True
    return None


def _field_sql(expr) -> str | None:
    if not isinstance(expr, dict):
        return None
    if expr.get("sql"):
        return expr["sql"]
    for d in (expr.get("nonportable_dialects") or expr.get("dialects") or []):
        if isinstance(d, dict) and str(d.get("dialect", "")).upper() in ("OSSIE_SQL_2026", "ANSI_SQL") and d.get("expression"):
            return d["expression"]
    return None


def _unknown(obj: dict, kind: str, where: str, out: list[dict], old: list[dict]) -> None:
    for k in obj:
        if k in _KNOWN[kind]:
            continue
        if k in _OLD and _OLD[k] in _KNOWN[kind]:
            old.append({"where": where, "key": k, "now": _OLD[k]})
            continue
        out.append({"where": where, "key": k, "why": f"not a property of an Ossie {kind} in {VERSION}; not read"})


def candidates(schema, read_result: dict, prefix: str | None = None, every: bool = False) -> dict:
    """What the document declares, on the schema's tables, in the shape csn.plan's report has: keys, links, what was not
    applied and why, what is not understood, and what did not map. Nothing is counted here.

    OSSIE2: with `every` (ossie_check.py, which counts and plans nothing) no key is chosen and no link is held back
    because of one: `declared_keys` has every primary and unique key and `declared_links` every relationship whose names
    map to columns, two datasets on one table included; `keys`, `key_from` and `links` stay empty."""
    from .csn import norm, table_names
    doc = read_result["doc"] if "doc" in read_result else read_result
    unknown: list[dict] = []
    old: list[dict] = []
    not_applied: list[dict] = []
    read_not_applied: dict[str, list[str]] = {}

    def later(kind: str, where: str) -> None:
        read_not_applied.setdefault(kind, []).append(where)

    _unknown(doc, "root", "model", unknown, old)
    for k in ("ai_context", "metrics"):
        if doc.get(k):
            later(k, "model")
    for x in doc.get("nonportable_extensions") or doc.get("custom_extensions") or []:
        later("nonportable_extensions", f"model ({x.get('vendor_name') if isinstance(x, dict) else '?'})")

    index: dict[str, list[str]] = {}
    for t in schema:
        for n in table_names(t.name, prefix):
            index.setdefault(n, []).append(t.name)
    matched: dict[str, dict] = {}
    claims: dict[str, list[str]] = {}
    unmatched: list[dict] = []
    ambiguous: list[dict] = []
    ds_list = [d for d in (doc.get("datasets") or []) if isinstance(d, dict)]
    by_name = {}
    for d in ds_list:
        dn = str(d.get("name") or "")
        by_name[dn.lower()] = d
        _unknown(d, "dataset", f"dataset {dn}", unknown, old)
        last = re.split(r"\.", str(d.get("source") or ""))[-1].strip('"[]`') if d.get("source") else ""
        tried = [x for x in (last, dn) if x]
        hits: list[str] = []
        how = ""
        for nm, h in ((tried[0] if tried else "", "source"), (dn, "name")):
            hits = sorted(set(index.get(norm(nm), []))) if nm else []
            if hits:
                how = h
                break
        if len(hits) > 1:
            ambiguous.append({"dataset": dn, "tables": hits, "why": f"{len(hits)} tables answer to {dn}; give the prefix"})
        elif not hits:
            unmatched.append({"dataset": dn, "source": d.get("source"), "why": "no table of the schema carries its source's or its name"})
        else:
            claims.setdefault(hits[0], []).append(dn)
            matched[dn] = {"table": hits[0], "by": how}
    for table, dns in claims.items():
        if len(dns) > 1 and not every:
            ambiguous.append({"table": table, "datasets": dns, "why": "two datasets answer to this table"})
            for dn in dns:
                matched.pop(dn, None)

    # fields -> columns, per matched dataset
    columns: dict[str, dict[str, str]] = {}
    field_mode: dict[str, str] = {}
    for d in ds_list:
        dn = str(d.get("name") or "")
        for k in ("ai_context", "metrics"):
            if d.get(k):
                later(k, f"dataset {dn}")
        for x in d.get("nonportable_extensions") or d.get("custom_extensions") or []:
            later("nonportable_extensions", f"dataset {dn} ({x.get('vendor_name') if isinstance(x, dict) else '?'})")
        if dn not in matched:
            continue
        t = schema[matched[dn]["table"]]
        cols = {c.name.lower(): c.name for c in t.columns}
        exact = {c.name: c.name for c in t.columns}
        fmap: dict[str, str] = {}
        fields = d.get("fields")
        if fields:
            field_mode[dn] = "fields"
            for f in fields:
                if not isinstance(f, dict):
                    continue
                fname = str(f.get("name") or "")
                _unknown(f, "field", f"dataset {dn} field {fname}", unknown, old)
                if isinstance(f.get("expression"), dict):
                    _unknown(f["expression"], "expression", f"dataset {dn} field {fname} expression", unknown, old)
                ident = _ident(_field_sql(f.get("expression")))
                col = None
                if ident:
                    c, quoted = ident
                    col = exact.get(c) if quoted else cols.get(c.lower())
                    if col is None and quoted and c.lower() in cols:
                        col = cols[c.lower()]
                        not_applied.append({"field": f"{dn}.{fname}", "why": f"the quoted identifier \"{c}\" matched the column "
                                            f"{col} without case", "applied": True})
                if col is None:
                    not_applied.append({"field": f"{dn}.{fname}", "expression": _field_sql(f.get("expression")),
                                        "why": "not a column of " + t.name + (" (a computed field: Krusgraph relates tables on columns)"
                                                                              if not ident else "")})
                    continue
                fmap[fname.lower()] = col
        else:                                    # Fabric's flavour: no fields, so names are the table's columns
            field_mode[dn] = "columns"
            fmap = dict(cols)
        columns[dn] = fmap

    def resolve(dn: str, names, what: str, label: str) -> list[str] | None:
        fmap = columns.get(dn, {})
        out = []
        for n in names or []:
            c = fmap.get(str(n).lower())
            if c is None:
                not_applied.append({what: label, "names": [str(x) for x in names],
                                    "why": f"{n} is not a field of {dn} that is a column of {matched[dn]['table']}"})
                return None
            out.append(c)
        return out or None

    keys: dict[str, list[str]] = {}
    key_from: dict[str, str] = {}
    declared_keys: list[dict] = []
    for d in ds_list:
        dn = str(d.get("name") or "")
        if dn not in matched:
            continue
        if d.get("primary_key"):
            cols = resolve(dn, d["primary_key"], "key", matched[dn]["table"])
            if cols and every:
                declared_keys.append({"dataset": dn, "table": matched[dn]["table"], "columns": cols, "as": "primary_key"})
            elif cols:
                keys[matched[dn]["table"]] = cols
                key_from[matched[dn]["table"]] = "primary_key"
        for u in d.get("unique_keys") or []:
            if every:
                if (cols := resolve(dn, u, "key", matched[dn]["table"])):
                    declared_keys.append({"dataset": dn, "table": matched[dn]["table"], "columns": cols, "as": "unique_keys"})
                continue
            later("unique_keys", f"dataset {dn}: {', '.join(map(str, u))}")

    links: list[dict] = []
    rel_list = [r for r in (doc.get("relationships") or []) if isinstance(r, dict)]
    implied: dict[str, list[tuple[list[str], str]]] = {}
    staged: list[tuple[dict, str, list[str], str, list[str], str]] = []
    for r in rel_list:
        rn = str(r.get("name") or "")
        _unknown(r, "relationship", f"relationship {rn}", unknown, old)
        if r.get("ai_context"):
            later("ai_context", f"relationship {rn}")
        for x in r.get("nonportable_extensions") or r.get("custom_extensions") or []:
            later("nonportable_extensions", f"relationship {rn} ({x.get('vendor_name') if isinstance(x, dict) else '?'})")
        a, b = str(r.get("from") or ""), str(r.get("to") or "")
        fc, tc = list(r.get("from_columns") or []), list(r.get("to_columns") or [])
        if not fc or len(fc) != len(tc):
            not_applied.append({"relationship": rn, "why": "from_columns and to_columns must name the same number of fields"})
            continue
        miss = [x for x in (a, b) if x not in matched]
        if miss:
            not_applied.append({"relationship": rn, "why": f"no table for dataset {', '.join(miss)}"})
            continue
        card = str(r.get("cardinality") or "ManyToOne")
        if card not in ("ManyToOne", "OneToMany", "OneToOne"):
            not_applied.append({"relationship": rn, "why": f"cardinality {card} is not one of ManyToOne, OneToMany, OneToOne"})
            continue
        if card == "OneToMany":                  # `to` is the many side: Krusgraph's link runs from the many side
            a, b, fc, tc = b, a, tc, fc
        sc = resolve(a, fc, "relationship", rn)
        tcols = resolve(b, tc, "relationship", rn) if sc else None
        if not sc or not tcols:
            continue
        staged.append((r, a, sc, b, tcols, card))
        if field_mode.get(b) == "columns":
            implied.setdefault(matched[b]["table"], []).append((tcols, rn))
    declared_links = [{"name": str(r.get("name") or ""), "source": matched[a]["table"], "source_cols": sc,
                       "target": matched[b]["table"], "target_cols": tcols, "cardinality": card} for r, a, sc, b, tcols, card in staged]
    if every:                                    # nothing below chooses a key or holds a link back
        implied, staged = {}, []
    # a dataset with neither fields nor primary_key (Fabric's flavour, whose Publish omits both): the `to` side of its
    # relationships names its key when they all agree, since Fabric's `to` column must hold unique values
    for table, uses in implied.items():
        if table in keys:
            continue
        sets = {tuple(c.lower() for c in cols) for cols, _ in uses}
        if len(sets) == 1:
            keys[table] = list(uses[0][0])
            key_from[table] = "the to side of " + ", ".join(sorted({rn for _, rn in uses}))
        else:
            not_applied.append({"key": table, "why": "its relationships point at different columns and it declares no "
                                f"primary_key: {'; '.join('+'.join(c) for c, _ in uses)}"})
    for r, a, sc, b, tcols, card in staged:
        rn = str(r.get("name") or "")
        ta, tb = matched[a]["table"], matched[b]["table"]
        tk = keys.get(tb)
        if tk is None or [c.lower() for c in tk] != [c.lower() for c in tcols]:
            not_applied.append({"relationship": rn, "why": f"{tb}.{'+'.join(tcols)} is not {tb}'s declared key "
                                f"({'+'.join(tk) if tk else 'none'}); Krusgraph's links point at a table's key"})
            continue
        note = f"{PROVENANCE}: relationship {rn}" + ("" if card == "ManyToOne" or not r.get("cardinality") else f" ({card})")
        links.append({"source": ta, "source_cols": sc, "target": tb, "target_cols": tcols, "rule": RULE,
                      "provenance": PROVENANCE, "declared_in": [{"relationship": rn, "from": r.get("from"), "to": r.get("to"),
                                                                  **({"cardinality": card} if r.get("cardinality") else {})}],
                      "note": note})
    for m in doc.get("metrics") or []:
        if isinstance(m, dict):
            _unknown(m, "metric", f"metric {m.get('name')}", unknown, old)
    return {
        "rule": RULE, "provenance": PROVENANCE, "version": read_result.get("version", str(doc.get("version") or "")),
        "notes": list(read_result.get("notes") or []), "file": read_result.get("file", ""),
        "status": "declared by an Ossie document, not verified against the rows: validate_plan counts it once it is fed to "
                  "the plan",
        "model": doc.get("name"), "datasets": len(ds_list),
        "matched": matched, "fields_read_as": field_mode,
        "keys": keys, "key_from": key_from, "links": links, "not_applied": not_applied,
        "unmatched": unmatched, "ambiguous": ambiguous, "unknown": unknown, "old_names": old,
        "read_not_applied": {k: v for k, v in sorted(read_not_applied.items())},
        "read_not_applied_why": ("Read and kept in the document, not applied to the plan: Krusgraph plans keys and links. "
                                 "Metrics, unique keys besides the key, ai_context and other tools' extensions are listed so "
                                 "nothing is dropped silently."),
        **({"declared_keys": declared_keys, "declared_links": declared_links} if every else {}),
    }


def plan(schema, document, prefix: str | None = None, **kwargs):
    """infer.plan with what the Ossie document declares: (plan, report). The declared keys go in as keys and the links as
    confirmed links, both with the rule RULE, the way csn.plan feeds a CSN; keys and confirmed links the caller passes still
    win. Nothing is counted here: validate_plan counts the declared keys and links against the rows like any other, and a
    link the rows contradict shows as such."""
    from .infer import plan as _plan
    rr = document if isinstance(document, dict) and "doc" in document else read(document)
    report = candidates(schema, rr, prefix)
    given = {str(k).lower() for k in (kwargs.get("keys") or {})}
    mine = {t: cols for t, cols in report["keys"].items() if cols and t.lower() not in given}
    keep, dropped = [], []
    for r in report["links"]:                       # a link stands while its target's key is the declared one
        tk = mine.get(r["target"])
        if tk is not None and [c.lower() for c in tk] == [c.lower() for c in r["target_cols"]]:
            keep.append(r)
        else:
            dropped.append({"relationship": r["declared_in"][0]["relationship"],
                            "why": f"{r['target']}'s key is not the declared one here (a key given by the caller wins)"})
    confirmed = [{"source": r["source"], "source_cols": r["source_cols"], "target": r["target"], "target_cols": r["target_cols"]}
                 for r in keep]
    p = _plan(schema, keys={**mine, **(kwargs.pop("keys", None) or {})},
              confirmed=confirmed + list(kwargs.pop("confirmed", None) or []), **kwargs)
    for t, cols in mine.items():
        if t in p.keys and p.keys[t][1] == "K1" and [c.lower() for c in p.keys[t][0]] == [c.lower() for c in cols]:
            p.keys[t] = (p.keys[t][0], RULE)
    ours = {(r["source"], tuple(c.lower() for c in r["source_cols"]), r["target"]): r for r in keep}
    for rel in p.relationships:
        r = ours.get(rel.key)
        if r is not None and rel.rule == "confirmed":
            rel.rule = RULE
            rel.note = r["note"]
    report = {**report, "keys": mine, "links": keep, "not_applied": report["not_applied"] + dropped,
              "status": "declared by an Ossie document, not verified against the rows: validate_plan counts it"}
    return p, report


# --------------------------------------------------------------------------------------------------------------------
# command line


def _schema_from(args):
    """The schema to plan on: a sample name or an information-schema CSV/JSON file (schema.Schema's readers)."""
    from .schema import Schema
    if args.sample:
        from .platforms import local
        return local.sample_source().schema if args.sample == "shop" else _named_sample(args.sample)
    if args.schema_file:
        p = Path(args.schema_file)
        text = p.read_text(encoding="utf-8-sig")
        if p.suffix.lower() == ".json":
            rows = json.loads(text)
            return Schema.from_information_schema([tuple(r) if isinstance(r, list) else
                                                   (r.get("schema", "dbo"), r["table"], r["column"], r.get("type", "string"), i)
                                                   for i, r in enumerate(rows, 1)], schema=args.schema or "dbo")
        import csv
        import io
        rows = [{str(k).strip().lower(): v for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(text))]
        if rows and "table_name" in rows[0] and "column_name" in rows[0]:     # an INFORMATION_SCHEMA.COLUMNS export, as the CLI's
            rows = [{"schema": r.get("table_schema"), "table": r["table_name"], "column": r["column_name"],
                     "type": r.get("data_type"), "at": r.get("ordinal_position")} for r in rows]
        elif rows and not {"table", "column"} <= set(rows[0]):
            raise SystemExit("--schema-file needs the columns table and column (type and schema are optional), or the "
                             "table_name and column_name of an INFORMATION_SCHEMA.COLUMNS export")
        # the file's own schema when it holds one only; several without dbo need --schema
        named = sorted({r["schema"] for r in rows if r.get("schema")})
        if not args.schema and len(named) > 1 and "dbo" not in named:
            raise SystemExit("--schema-file holds several schemas; name one with --schema: " + ", ".join(named))
        schema = args.schema or (named[0] if len(named) == 1 else "dbo")
        return Schema.from_information_schema([(r.get("schema") or schema, r["table"], r["column"], r.get("type") or "string",
                                                int(r["at"]) if str(r.get("at") or "").isdigit() else i)
                                               for i, r in enumerate(rows, 1)], schema=schema)
    raise SystemExit("give --sample shop|sap_demo|sap_sd or --schema-file (CSV with table,column[,type,schema] or an INFORMATION_SCHEMA.COLUMNS export, or JSON)")


def _named_sample(name: str):
    if name == "sap_demo":
        from . import sap_demo
        return sap_demo.sqlite()[0]
    if name == "sap_sd":
        from . import sap_sample
        src = sap_sample.source("sap_sd")
        try:
            return src.schema
        finally:
            src.close()
    raise SystemExit(f"unknown sample {name}: shop, sap_demo or sap_sd")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m fabric_backend.ossie",
                                 description="Write the plan as Apache Ossie YAML, or read Ossie YAML as declared candidates. "
                                             "Nothing is sent anywhere; no rows are read.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("export", "import"):
        s = sub.add_parser(cmd)
        s.add_argument("--sample", choices=("shop", "sap_demo", "sap_sd"), help="a synthetic sample's schema")
        s.add_argument("--schema-file", help="the tables and columns: CSV (table,column[,type,schema], or an INFORMATION_SCHEMA.COLUMNS export) or JSON")
        s.add_argument("--schema", default=None, help="the schema name for --schema-file (default dbo)")
        s.add_argument("--tables", nargs="*", default=None)
        if cmd == "export":
            s.add_argument("--name", default="semantic_model")
            s.add_argument("--show-personal-data", action="store_true")
            s.add_argument("--out", help="write the YAML here (default: print it)")
        else:
            s.add_argument("file", help="the Ossie YAML or JSON document")
            s.add_argument("--prefix", default=None)
    a = ap.parse_args(argv)
    from .infer import plan as _plan
    schema = _schema_from(a)
    if a.cmd == "export":
        out = export(_plan(schema), name=a.name, tables=a.tables, show_personal_data=a.show_personal_data)
        text = next(iter(out["parts"].values()))
        if a.out:
            Path(a.out).write_text(text, encoding="utf-8")
            rest = {k: v for k, v in out.items() if k != "parts"}
            print(json.dumps({"written_to_file": a.out, **rest}, indent=2))
        else:
            print(text, end="")
        return 0
    p, report = plan(schema, a.file, a.prefix)
    print(json.dumps({"keys": {t: {"columns": c, "rule": r} for t, (c, r) in sorted(p.keys.items())},
                      "relationships": [{"from": r.source, "columns": r.source_cols, "to": r.target, "to_columns": r.target_cols,
                                         "rule": r.rule} for r in p.relationships],
                      "report": report,
                      "next": "validate_plan counts these keys and links against the rows; nothing here is trusted until it is counted"},
                     indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
