"""Round MIGSEM1 (27 December 2026): the source's semantic layer as declared candidates, behind
KRUSGRAPH_MIGRATION_SEMANTIC (off by default; off, every plan, answer and report is as before, byte for byte).

A semantic layer names keys and joins that nobody enforces. Snowflake's semantic views, Databricks' metric views and
Apache Ossie documents all carry them, and Ossie says so in its own words: "Cardinality is informational and does not
imply referential integrity" (core-spec/spec.md, Cardinality). This module reads such a file from the migration export
and makes its keys and relationships candidates of the migration plan with a rule of their own, so the same count as
MIGKEYS1's (declared.py: validate_plan on the landed rows) says whether each one holds. Only one that holds is offered;
a relationship that is declared and does not hold is a finding, never offered. Measures and dimensions are listed as
"what the semantic layer defines", their expressions as text. Krusgraph translates no expression (no DAX of its own);
the answer names the paths that exist, as possible paths, not as something Krusgraph did.

Formats read, each from its own page (read 27 December 2026; the page's date where it has one):

  Ossie             github.com/apache/ossie core-spec/spec.md (version 0.3.0.dev0, a draft) and its version history:
                    one model at the root (0.3.0.dev0), or the earlier `semantic_model` array with one model (0.1.1,
                    the only release; "Earlier releases and earlier development snapshots use a semantic_model array").
                    Versions read: 0.1.1, 0.2.0.dev0 and 0.3.0.dev0. Snowflake's SYSTEM$READ_OSSIE_YAML_FROM_SEMANTIC_VIEW
                    returns `version: "0.1.1"` with the `semantic_model` array (docs.snowflake.com, preview, no date);
                    Fabric's semantic views take 0.2.0.dev0, with no fields and relationships on columns
                    (learn.microsoft.com/fabric/fundamentals/semantic-views-yaml-reference, updated 2026-11-20).
  Snowflake         the semantic view YAML specification (docs.snowflake.com/en/user-guide/views-semantic/
                    semantic-view-yaml-spec, no date): `tables` with `base_table`, `primary_key.columns`,
                    `unique_keys[].columns`, dimensions, time_dimensions, facts and metrics; `relationships` with
                    left_table, right_table and relationship_columns. The page names no version field.
  Databricks        the metric view YAML reference (docs.databricks.com/aws/en/uc-semantics/metric-views/yaml-reference,
                    23 Dec 2026) and its feature availability page (specification versions 0.1 and 1.1): `source`,
                    `joins` (name, source, on or using, cardinality many_to_one by default or one_to_many, nested
                    joins), fields (or dimensions) and measures.

How a declaration becomes a candidate: a dataset (a Snowflake logical table, a metric view's source or join) maps to the
export's table by the last part of its source; a key or relationship that names a field maps to the field's column when
the field's expression is one column; the one side of a relationship (`to` for ManyToOne and OneToOne, `from` for
OneToMany) is that table's key when the dataset declares none, since the cardinality says each row there is matched at
most once. The reading itself is fabric_backend/ossie.py's (round OS1): the Snowflake and Databricks files are first
written as the same Ossie shape. A key the source's metadata already declares wins (the plan takes one key per table);
the same key declared in both places is counted once and shown in both.

What is never done, and refused: a file is parsed by the restricted YAML reader of repo_hints.py (data only; anchors,
aliases, tags and several documents in a file are refused with the line), never with a loader that builds objects; a
file over MAX_FILE_BYTES, more than MAX_FILES files, or more than MAX_TOTAL_BYTES together are not read; a version a
format's page does not show is read for its measures but none of its keys or relationships is counted (not_counted with
the reason). Nothing is fetched, connected or kept. Tested on synthetic files written for the tests; not yet tried live.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

ENV = "KRUSGRAPH_MIGRATION_SEMANTIC"
_ON = ("1", "true", "yes", "on")
RULE_PREFIX = "semantic layer, "
LABEL = {"ossie": "Ossie", "snowflake": "Snowflake semantic view", "databricks": "Databricks metric view"}
VERSIONS = {"ossie": ("0.1.1", "0.2.0.dev0", "0.3.0.dev0"), "databricks": ("0.1", "1.1")}
MAX_FILE_BYTES = 512 * 1024          # one semantic file; larger is not opened
MAX_FILES = 20                       # Fabric's semantic views take up to 20 YAML files per view; the same cap here
MAX_TOTAL_BYTES = 2 * 1024 * 1024    # the semantic files together
MAX_ITEMS = 5000                     # datasets, fields, metrics, joins and relationships in one file
MAX_LISTED = 200                     # measures and dimensions listed per file
MAX_EXPR = 2000                      # characters of one expression shown
READ = "27 December 2026"
INFORMATIONAL = ("Ossie's specification: \"Cardinality is informational and does not imply referential integrity, join "
                 "type, or filter propagation.\"")

SOURCES = [
    {"what": "Apache Ossie core specification (version 0.3.0.dev0, a draft) and its version history",
     "source": "https://raw.githubusercontent.com/apache/ossie/main/core-spec/spec.md", "read": READ},
    {"what": "Snowflake: SYSTEM$READ_OSSIE_YAML_FROM_SEMANTIC_VIEW (preview), returns version \"0.1.1\" in a semantic_model array",
     "source": "https://docs.snowflake.com/en/sql-reference/functions/system_read_ossie_yaml_from_semantic_view", "read": READ},
    {"what": "Snowflake: YAML specification for semantic views",
     "source": "https://docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec", "read": READ},
    {"what": "Databricks: metric view YAML reference (updated 23 Dec 2026)",
     "source": "https://docs.databricks.com/aws/en/uc-semantics/metric-views/yaml-reference", "read": READ},
    {"what": "Databricks: metric view feature availability, YAML specification versions 0.1 and 1.1 (updated 23 Dec 2026)",
     "source": "https://docs.databricks.com/aws/en/uc-semantics/metric-views/feature-availability", "read": READ},
    {"what": "Fabric: semantic view YAML syntax reference, supported version 0.2.0.dev0 (updated 2026-11-20)",
     "source": "https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-yaml-reference", "read": READ},
]

PATHS = [
    {"path": "Fabric semantic views (preview)",
     "says": "a metric is published to the generated semantic model when it carries a DAX dialect entry; other dialects are "
             "recognised and not published; a relationship takes one column on each side; primary_key, unique_keys and "
             "fields are omitted with a warning",
     "source": "https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-yaml-reference", "updated": "2026-11-20",
     "read": READ},
    {"path": "Apache Ossie's converter for Power BI (github.com/apache/ossie-converters, folder microsoft)",
     "says": "converts between Ossie and a Power BI semantic model offline; its README says it targets Ossie 0.3.0.dev0 and "
             "that a Power BI export also accepts a 0.1.1 document with one model in a semantic_model array",
     "source": "https://raw.githubusercontent.com/apache/ossie-converters/main/microsoft/README.md", "read": READ},
]
PATHS_NOTE = ("Possible paths for the measures, as their own pages describe them. Krusgraph translates no expression "
              "and has not tried these paths.")


def on(environ=None) -> bool:
    """KRUSGRAPH_MIGRATION_SEMANTIC: a semantic-layer file in the migration export is read. Off by default."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def rule(fmt: str) -> str:
    return RULE_PREFIX + LABEL[fmt]


def is_rule(r) -> bool:
    return str(r or "").startswith(RULE_PREFIX)


# ------------------------------------------------------------------ which files ------------------------------------

_ROOT = re.compile(r"^(?:---\s*)?$|^#")
_YAML_KEY = re.compile(r"^(version|name|semantic_model|datasets|tables|source|joins|measures|relationships|description)\s*:(\s|$)")


def _looks_semantic(name: str, body) -> bool:
    """By name (.yaml or .yml), or by content for a name that is not .csv or .json: YAML whose first key is one a
    semantic file starts with. A CSV header or JSON text never matches."""
    if not isinstance(body, str):
        return False
    low = str(name).strip().lower()
    if low.endswith((".yaml", ".yml")):
        return True
    if low.endswith((".csv", ".json")):
        return False
    for line in body.lstrip("\ufeff").splitlines()[:50]:
        s = line.strip()
        if _ROOT.match(s):
            continue
        return bool(_YAML_KEY.match(s))
    return False


def split(export) -> tuple[object, list[dict]]:
    """(the export without its semantic files, the semantic files [{name, text} or {name, refused}]). The export comes
    back as the same object when it holds none, so the rest of the plan reads exactly what it read before."""
    files: list[dict] = []
    if isinstance(export, dict):
        rest = {}
        for name, body in export.items():
            if _looks_semantic(name, body):
                files.append(_take(str(name), body.encode("utf-8"), files))
            else:
                rest[name] = body
        return (rest if files else export), files
    p = Path(export) if isinstance(export, (str, Path)) else None
    if p is not None and p.is_dir():
        for f in sorted(p.iterdir()):
            if f.is_file() and f.suffix.lower() in (".yaml", ".yml"):
                size = f.stat().st_size
                files.append(_take(f.name, None if size > MAX_FILE_BYTES else f.read_bytes(), files, size))
    return export, files


def _take(name: str, data: bytes | None, before: list[dict], size: int | None = None) -> dict:
    n = size if data is None else len(data)
    if len(before) >= MAX_FILES:
        return {"name": name, "bytes": n, "refused": f"not read: more than {MAX_FILES} semantic files in one export"}
    if data is None or n > MAX_FILE_BYTES:
        return {"name": name, "bytes": n, "refused": f"not read: {n} bytes, over {MAX_FILE_BYTES} bytes for one semantic file"}
    if sum(x.get("bytes", 0) for x in before if "text" in x) + n > MAX_TOTAL_BYTES:
        return {"name": name, "bytes": n, "refused": f"not read: the semantic files together are over {MAX_TOTAL_BYTES} bytes"}
    return {"name": name, "bytes": n, "text": data.decode("utf-8-sig", errors="replace")}


# ------------------------------------------------------------------ parsing ----------------------------------------

_BLOCK = re.compile(r"""^(?P<head>(?P<lead>\s*(?:-\s+)*)(?:[A-Za-z_](?:[\w .-]*[\w.-])?|'[^']*'|"[^"]*")\s*:)\s+(?P<style>[|>])[-+]?[1-9]?\s*(?:#.*)?$""")


def _blocks(text: str) -> str:
    """Block texts (`expr: |` and `>`) written as one quoted line each, so the restricted reader keeps the expression;
    the lines they took stay as empty lines, so every line number is as in the file."""
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = _BLOCK.match(lines[i])
        if not m:
            out.append(lines[i])
            i += 1
            continue
        base = len(m.group("lead"))
        j, body = i + 1, []
        while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip(" ")) > base):
            body.append(lines[j])
            j += 1
        while body and not body[-1].strip():
            body.pop()
            j -= 1
        pad = min((len(x) - len(x.lstrip(" ")) for x in body if x.strip()), default=0)
        rows = [x[pad:] if x.strip() else "" for x in body]
        if m.group("style") == ">":
            value = re.sub(r"(?<!\n)\n(?!\n)", " ", "\n".join(rows)).strip()
        else:
            value = "\n".join(rows).strip("\n")
        out.append(m.group("head") + " " + json.dumps(value, ensure_ascii=False))
        out += [""] * (j - i - 1)
        i = j
    return "\n".join(out)


def _plain(x):
    """The reader's maps and lists as plain dicts and lists."""
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_plain(v) for v in x]
    return x


def _version(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return repr(v)
    return str(v).strip()


def _items(doc) -> int:
    n = 0
    stack = [doc]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            n += 1
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)
    return n


def detect(doc) -> str | None:
    if not isinstance(doc, dict):
        return None
    if "semantic_model" in doc or "datasets" in doc:
        return "ossie"
    if isinstance(doc.get("tables"), list) and "source" not in doc:
        return "snowflake"
    if "source" in doc and any(k in doc for k in ("joins", "fields", "dimensions", "measures")):
        return "databricks"
    return None


def read_file(f: dict) -> dict:
    """One semantic file: {file, sha256, bytes, read, why, format, version, version_known, model, doc, defines, dropped}."""
    from ..repo_hints import YamlRefused, load_yaml
    out = {"file": f["name"], "bytes": f.get("bytes", 0), "read": False}
    if "refused" in f:
        return {**out, "why": f["refused"]}
    text = f["text"]
    out["sha256"] = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
    try:
        doc = _plain(load_yaml(_blocks(text)))
    except YamlRefused as e:
        return {**out, "why": f"not read: the YAML is not read at line {e.line}: {e.why}"}
    except (ValueError, IndexError, KeyError, TypeError, RecursionError) as e:
        return {**out, "why": f"not read: the YAML is not read ({type(e).__name__})"}
    if _items(doc) > MAX_ITEMS:
        return {**out, "why": f"not read: more than {MAX_ITEMS} entries in one file"}
    fmt = detect(doc)
    if fmt is None:
        return {**out, "why": "not read: not an Ossie document, a Snowflake semantic view or a Databricks metric view "
                              "(no datasets or semantic_model, no tables, no source with joins, fields or measures)"}
    try:
        conv = {"ossie": _from_ossie, "snowflake": _from_snowflake, "databricks": _from_databricks}[fmt](doc)
    except ValueError as e:
        return {**out, "format": fmt, "label": LABEL[fmt], "why": f"not read: {e}"}
    version = _version(doc.get("version"))
    known = VERSIONS.get(fmt)
    out.update({"read": True, "why": None, "format": fmt, "label": LABEL[fmt], "rule": rule(fmt), "version": version or None,
                "model": conv["model"], **conv})
    if known is None:
        out["version_known"] = True
        out["version_note"] = "the format's page names no version field"
    elif version in known:
        out["version_known"] = True
    else:
        out["version_known"] = False
        out["why"] = (f"not counted: version {version or '(none)'} is not one the {LABEL[fmt]} sources show "
                      f"({', '.join(known)}); its keys and relationships are listed, none is counted")
    return out


# ------------------------------------------------------------------ the three formats -------------------------------

def _expr_text(expr) -> tuple[str, str]:
    """(text, dialect) of an Ossie expression: the portable `sql`, else the first dialect entry."""
    if isinstance(expr, str):
        return expr, ""
    if not isinstance(expr, dict):
        return "", ""
    if expr.get("sql") not in (None, ""):
        return str(expr["sql"]), "OSSIE_SQL_2026"
    for d in expr.get("nonportable_dialects") or expr.get("dialects") or []:
        if isinstance(d, dict) and d.get("expression") not in (None, ""):
            return str(d["expression"]), str(d.get("dialect") or "")
    return "", ""


def _cut(s: str) -> str:
    s = str(s)
    return s if len(s) <= MAX_EXPR else s[:MAX_EXPR] + " ... (cut)"


def _defined(kind: str, name, dataset, text: str, dialect: str = "") -> dict:
    return {"name": str(name or ""), "dataset": dataset, "kind": kind, "expression": _cut(text), **({"dialect": dialect} if dialect else {})}


_QUERY = re.compile(r"^\s*\(?\s*(select|with|from|values)\b", re.I)


def _table_source(source) -> tuple[str | None, str]:
    """(a dotted table reference, why not) for a dataset source: a table, never a query."""
    if isinstance(source, dict):
        if source.get("kind") == "table" and isinstance(source.get("identifier"), list) and source["identifier"]:
            return ".".join(str(x) for x in source["identifier"]), ""
        return None, f"its source is of kind {source.get('kind')!r}, not a table"
    s = str(source or "").strip()
    if not s:
        return None, "it names no source"
    if _QUERY.match(s) or re.search(r"\s", s.strip('"`[]')):
        return None, "its source is a query, not a table"
    return s, ""


def _list(x) -> list:
    return x if isinstance(x, list) else ([] if x in (None, "") else [x])


def _from_ossie(doc: dict) -> dict:
    from .. import ossie
    rr = ossie.read(doc)                                   # the semantic_model wrapper with one model is unwrapped there
    d = rr["doc"]
    datasets, defines, dropped = [], {"measures": [], "dimensions": []}, []
    for ds in _list(d.get("datasets")):
        if not isinstance(ds, dict):
            continue
        dn = str(ds.get("name") or "")
        src, why = _table_source(ds.get("source"))
        fields = []
        for f in _list(ds.get("fields")):
            if not isinstance(f, dict):
                continue
            text, dia = _expr_text(f.get("expression"))
            fields.append({"name": str(f.get("name") or ""), "expression": {"sql": text}})
            dim = f.get("dimension")
            kind = ("time dimension" if isinstance(dim, dict) and dim.get("is_time") else "dimension") if dim is not None else "field"
            defines["dimensions"].append(_defined(kind, f.get("name"), dn, text, dia))
        for mt in _list(ds.get("metrics")):
            if isinstance(mt, dict):
                text, dia = _expr_text(mt.get("expression"))
                defines["measures"].append(_defined("metric", mt.get("name"), dn, text, dia))
        datasets.append({"name": dn, "source": src, "not_table": why, "primary_key": _list(ds.get("primary_key")),
                         "unique_keys": [_list(u) for u in _list(ds.get("unique_keys"))], "fields": fields or None})
    for mt in _list(d.get("metrics")):
        if isinstance(mt, dict):
            text, dia = _expr_text(mt.get("expression"))
            defines["measures"].append(_defined("metric", mt.get("name"), None, text, dia))
    rels = []
    for r in _list(d.get("relationships")):
        if not isinstance(r, dict):
            continue
        rels.append({"name": str(r.get("name") or ""), "from": str(r.get("from") or ""), "to": str(r.get("to") or ""),
                     "from_columns": _list(r.get("from_columns")), "to_columns": _list(r.get("to_columns")),
                     "cardinality": str(r.get("cardinality") or "ManyToOne"), "declared_cardinality": r.get("cardinality")})
    return {"model": d.get("name"), "datasets": datasets, "relationships": rels, "defines": defines, "dropped": dropped,
            "notes": list(rr.get("notes") or [])}


def _from_snowflake(doc: dict) -> dict:
    datasets, defines, dropped = [], {"measures": [], "dimensions": []}, []
    for t in _list(doc.get("tables")):
        if not isinstance(t, dict):
            continue
        tn = str(t.get("name") or "")
        bt = t.get("base_table") if isinstance(t.get("base_table"), dict) else {}
        if bt.get("definition"):
            src, why = None, "its base_table is a SQL query, not a table"
        elif bt.get("table"):
            src, why = ".".join(str(bt[k]) for k in ("database", "schema", "table") if bt.get(k)), ""
        else:
            src, why = None, "it names no base_table"
        pk = t.get("primary_key") if isinstance(t.get("primary_key"), dict) else {}
        for kind, key in (("dimension", "dimensions"), ("time dimension", "time_dimensions"), ("fact", "facts")):
            for f in _list(t.get(key)):
                if isinstance(f, dict):
                    defines["dimensions"].append(_defined(kind, f.get("name"), tn, str(f.get("expr") or "")))
        for mt in _list(t.get("metrics")):
            if isinstance(mt, dict):
                defines["measures"].append(_defined("metric", mt.get("name"), tn, str(mt.get("expr") or "")))
        datasets.append({"name": tn, "source": src, "not_table": why, "primary_key": _list(pk.get("columns")),
                         "unique_keys": [_list(u.get("columns")) for u in _list(t.get("unique_keys")) if isinstance(u, dict)],
                         "fields": None})
    for mt in _list(doc.get("metrics")):
        if isinstance(mt, dict):
            defines["measures"].append(_defined("metric", mt.get("name"), None, str(mt.get("expr") or "")))
    rels = []
    for r in _list(doc.get("relationships")):
        if not isinstance(r, dict):
            continue
        rn = str(r.get("name") or "")
        pairs = [c for c in _list(r.get("relationship_columns")) if isinstance(c, dict)]
        entry = {"name": rn, "from": str(r.get("left_table") or ""), "to": str(r.get("right_table") or ""),
                 "from_columns": [c.get("left_column") for c in pairs], "to_columns": [c.get("right_column") for c in pairs],
                 "cardinality": "ManyToOne", "declared_cardinality": None}
        odd = sorted({str(c.get("type")).lower() for c in pairs if c.get("type")})
        if odd:
            dropped.append({**entry, "why": f"not counted: an {' and '.join(x.upper() for x in odd)} join is not an equality join; "
                                              "Krusgraph counts equality joins only"})
        elif not pairs or any(not c.get("left_column") or not c.get("right_column") for c in pairs):
            dropped.append({**entry, "why": "not counted: each relationship column needs left_column and right_column"})
        else:
            rels.append(entry)
    return {"model": doc.get("name"), "datasets": datasets, "relationships": rels, "defines": defines, "dropped": dropped,
            "notes": ["Snowflake: the relationship type is inferred by Snowflake from the data and the primary keys; read "
                      "here as many to one, left_table to right_table"]}


_EQ = re.compile(r"^\s*([A-Za-z_`][\w`]*(?:\.[A-Za-z_`][\w`]*)*)\s*=\s*([A-Za-z_`][\w`]*(?:\.[A-Za-z_`][\w`]*)*)\s*$")


def _on_pairs(on: str, parent: str, parent_path: str, name: str) -> tuple[list, list, str]:
    """(parent columns, join columns, why not) from a join condition that is equalities joined by AND, each side
    qualified with the parent (`source` or the parent join's name) or the join's own name."""
    parts = re.split(r"(?<!\s)\s+and\s+", str(on).strip().strip("()"), flags=re.I)
    pc, jc = [], []
    for part in parts:
        m = _EQ.match(part)
        if not m:
            return [], [], f"the condition {on!r} is not equalities joined by AND"
        sides = []
        for ref in (m.group(1), m.group(2)):
            bits = [b.strip("`") for b in ref.split(".")]
            if len(bits) < 2:
                return [], [], (f"the condition {on!r} does not qualify its columns with {parent} or {name}, so which side a "
                                "column is on is not read")
            q, col = ".".join(bits[:-1]), bits[-1]
            side = "join" if q in (name, f"{parent_path}.{name}".lstrip(".")) else ("parent" if q in (parent, parent_path) else None)
            if side is None:
                return [], [], f"the condition {on!r} names {q}, neither {parent} nor {name}"
            sides.append((side, col))
        if {s for s, _ in sides} != {"parent", "join"}:
            return [], [], f"the condition {on!r} compares two columns of the same side"
        for s, col in sides:
            (pc if s == "parent" else jc).append(col)
    return pc, jc, ""


def _from_databricks(doc: dict) -> dict:
    datasets, defines, dropped, rels = [], {"measures": [], "dimensions": []}, [], []
    src, why = _table_source(doc.get("source"))
    datasets.append({"name": "source", "source": src, "not_table": why, "primary_key": [], "unique_keys": [], "fields": None})

    def joins(items, parent: str, parent_path: str):
        for j in _list(items):
            if not isinstance(j, dict):
                continue
            jn = str(j.get("name") or "")
            jsrc, jwhy = _table_source(j.get("source"))
            datasets.append({"name": jn, "source": jsrc, "not_table": jwhy, "primary_key": [], "unique_keys": [], "fields": None})
            card = str(j.get("cardinality") or "many_to_one").lower()
            entry = {"name": f"{parent}->{jn}", "from": parent, "to": jn, "from_columns": [], "to_columns": [],
                     "cardinality": {"many_to_one": "ManyToOne", "one_to_many": "OneToMany"}.get(card, card),
                     "declared_cardinality": j.get("cardinality") or "many_to_one (the default)",
                     **({"rely": j["rely"]} if isinstance(j.get("rely"), dict) else {})}
            cond = j.get("on", j.get(True))
            if j.get("using"):
                cols = [str(c) for c in _list(j["using"])]
                entry.update({"from_columns": cols, "to_columns": cols})
                bad = ""
            elif cond not in (None, ""):
                pc, jc, bad = _on_pairs(str(cond), parent, parent_path, jn)
                entry.update({"from_columns": pc, "to_columns": jc, "on": str(cond)})
            else:
                bad = "the join has neither on nor using"
            if card not in ("many_to_one", "one_to_many"):
                bad = f"cardinality {card} is not many_to_one or one_to_many"
            if bad:
                dropped.append({**entry, "why": f"not counted: {bad}"})
            else:
                rels.append(entry)
            joins(j.get("joins"), jn, f"{parent_path}.{jn}".lstrip(".") if parent_path else jn)

    joins(doc.get("joins"), "source", "")
    for f in _list(doc.get("fields")) + _list(doc.get("dimensions")):
        if isinstance(f, dict):
            defines["dimensions"].append(_defined("field", f.get("name"), None, str(f.get("expr") or "")))
    for mt in _list(doc.get("measures")):
        if isinstance(mt, dict):
            defines["measures"].append(_defined("measure", mt.get("name"), None, str(mt.get("expr") or "")))
    return {"model": None, "datasets": datasets, "relationships": rels, "defines": defines, "dropped": dropped, "notes": []}


# ------------------------------------------------------------------ declarations on a schema ------------------------

def _low(cols) -> tuple:
    return tuple(str(c).lower() for c in cols or [])


def _one_side(r: dict) -> tuple[str, list]:
    """The dataset and fields on the side matched at most once: `to` (ManyToOne, OneToOne), `from` (OneToMany)."""
    return (r["from"], r["from_columns"]) if r["cardinality"] == "OneToMany" else (r["to"], r["to_columns"])


def _keys_of(rd: dict) -> list[dict]:
    """Every key a file declares, in order: primary_key, unique_keys, then the one side of its relationships where the
    dataset declares no key and the relationships agree."""
    out = []
    implied: dict[str, dict] = {}
    for r in rd["relationships"]:
        ds, cols = _one_side(r)
        if r["cardinality"] in ("ManyToOne", "OneToMany", "OneToOne") and cols:
            implied.setdefault(ds, {}).setdefault(_low(cols), (list(cols), []))[1].append(r["name"])
    for d in rd["datasets"]:
        declared = ([(d["primary_key"], "primary_key")] if d["primary_key"] else []) + [(u, "unique_keys") for u in d["unique_keys"] if u]
        if not declared and d["name"] in implied:
            sets = implied[d["name"]]
            if len(sets) == 1:
                cols, names = next(iter(sets.values()))
                declared = [(cols, "implied by the cardinality of " + ", ".join(names))]
            else:
                out.append({"dataset": d["name"], "columns": [], "declared": "implied by the cardinality of its relationships",
                            "why": "not counted: its relationships point at different columns and it declares no key: "
                                   + "; ".join("+".join(c) for c, _ in sets.values())})
        for n, (cols, how) in enumerate(declared):
            out.append({"dataset": d["name"], "columns": [str(c) for c in cols], "declared": how, "first": n == 0})
    return out


def _ossie_doc(rd: dict, keys: list[dict]) -> dict:
    """The file as the Ossie shape ossie.candidates reads: datasets on tables only, one key each."""
    first = {k["dataset"]: k["columns"] for k in keys if k.get("first") and k["columns"]}
    ds = []
    for d in rd["datasets"]:
        if not d["source"]:
            continue
        x = {"name": d["name"], "source": d["source"]}
        if d["name"] in first:
            x["primary_key"] = list(first[d["name"]])
        if d["fields"]:
            x["fields"] = d["fields"]
        ds.append(x)
    rels = [{"name": r["name"], "from": r["from"], "to": r["to"], "from_columns": list(r["from_columns"]),
             "to_columns": list(r["to_columns"]), "cardinality": "ManyToOne" if r["cardinality"] == "OneToOne" else r["cardinality"]}
            for r in rd["relationships"]]
    return {"version": "0.3.0.dev0", "name": str(rd.get("model") or "semantic"), "datasets": ds, "relationships": rels}


def declarations(rd: dict, schema) -> dict:
    """One read file's keys and relationships on the schema: each with the table and columns it maps to when it maps,
    or the reason it does not. Nothing is counted here."""
    from .. import ossie
    fmt, said = rd["format"], f"declared in the semantic layer ({LABEL[rd['format']]}, {rd['file']}), not enforced"
    keys = _keys_of(rd)
    by_ds = {d["name"]: d for d in rd["datasets"]}
    cand = None
    if rd["version_known"]:
        cand = ossie.candidates(schema, {"doc": _ossie_doc(rd, keys), "version": "0.3.0.dev0", "notes": [], "file": rd["file"]})

    def ds_why(dn: str) -> str | None:
        d = by_ds.get(dn)
        if d is None:
            return f"not counted: no dataset {dn} in the file"
        if not d["source"]:
            return f"not counted: dataset {dn}: {d['not_table']}"
        if cand is not None and dn not in cand["matched"]:
            hit = next((x for x in cand["unmatched"] + cand["ambiguous"] if x.get("dataset") == dn or dn in (x.get("datasets") or [])), None)
            return f"not counted: dataset {dn}: " + (hit["why"] if hit else "no table of the export answers to it")
        return None

    def na_why(kind: str, label: str) -> str | None:
        for x in (cand or {}).get("not_applied") or []:
            if x.get(kind) == label:
                return "not counted: " + x["why"]
        return None

    out_keys = []
    for k in keys:
        e = {"dataset": k["dataset"], "columns": k["columns"], "declared": k["declared"], "declared_in": said, "rule": rule(fmt)}
        table = (cand or {}).get("matched", {}).get(k["dataset"], {}).get("table") if cand else None
        if table:
            e["table"] = table
        if "why" in k:
            e["why"] = k["why"]
        elif not rd["version_known"]:
            e["why"] = rd["why"]
        elif ds_why(k["dataset"]):
            e["why"] = ds_why(k["dataset"])
        elif not k.get("first"):
            e["why"] = "not counted: the plan takes one key per table (the first the dataset declares)"
        elif table in cand["keys"]:
            e["plan"] = {"table": table, "columns": list(cand["keys"][table])}
        else:
            e["why"] = na_why("key", table) or "not counted: a key field is not a column of the table"
        out_keys.append(e)

    out_links = []
    for r in rd["relationships"] + rd["dropped"]:
        e = {"relationship": r["name"], "from": r["from"], "to": r["to"], "from_columns": [str(c) for c in r["from_columns"]],
             "to_columns": [str(c) for c in r["to_columns"]], "cardinality": r["cardinality"], "declared_in": said, "rule": rule(fmt),
             **({"declared_cardinality": r["declared_cardinality"]} if r.get("declared_cardinality") else {}),
             **({"on": r["on"]} if r.get("on") else {}), **({"rely": r["rely"]} if r.get("rely") else {})}
        if "why" in r:
            e["why"] = r["why"]
        elif not rd["version_known"]:
            e["why"] = rd["why"]
        elif ds_why(r["from"]) or ds_why(r["to"]):
            e["why"] = ds_why(r["from"]) or ds_why(r["to"])
        else:
            hit = next((x for x in cand["links"] if x["declared_in"][0]["relationship"] == r["name"]), None)
            if hit is not None:
                e["plan"] = {k: (list(hit[k]) if isinstance(hit[k], list) else hit[k]) for k in ("source", "source_cols", "target", "target_cols")}
            else:
                e["why"] = na_why("relationship", r["name"]) or "not counted: it does not map to the tables' columns"
        out_links.append(e)
    return {"keys": out_keys, "links": out_links}


def read_all(files: list[dict]) -> list[dict]:
    return [read_file(f) for f in files]


def feed(readings: list[dict], m, schema, keys=None, confirmed=None) -> dict:
    """The declarations of every read file on `schema`, after what the source's metadata declares and what the caller
    gives: {"keys": {table: cols}, "confirmed": [...]} to pass to the plan, and the entries with their reasons."""
    from . import plan as _plan
    meta = _plan.candidates(m, schema)
    given = {str(t).lower() for t in (keys or {})}
    given_links = {(str(c.get("source", "")).lower(), _low(c.get("source_cols")), str(c.get("target", "")).lower())
                   for c in confirmed or []}
    mk = {t.lower(): (t, v["columns"]) for t, v in meta["keys"].items()}
    ml = {(x["source"].lower(), _low(x["source_cols"]), x["target"].lower()) for x in meta["links"]}
    src = m.source if m is not None else ""
    from . import metadata as md
    meta_label = md.LABEL.get(src, src)
    sem_keys: dict[str, list[str]] = {}
    sem_confirmed: list[dict] = []
    entries = {"keys": [], "links": []}
    final_key = lambda t: (list((keys or {}).get(next((k for k in keys or {} if str(k).lower() == t.lower()), ""), []))
                           if t.lower() in given else (list(mk[t.lower()][1]) if t.lower() in mk else sem_keys.get(t)))
    per_file = []
    for rd in readings:
        if not rd.get("read"):
            continue
        per_file.append(declarations(rd, schema))
    for dec in per_file:
        for e in dec["keys"]:
            x = e.get("plan")
            if x is not None:
                t, cols = x["table"], x["columns"]
                if t.lower() in given:
                    e["why"], e["plan"] = f"not counted: a key given in the call wins for {t}", None
                elif t.lower() in mk:
                    if _low(mk[t.lower()][1]) == _low(cols):
                        e["also"] = f"the same key is declared in {meta_label}'s metadata"
                    else:
                        e["why"] = (f"not counted: the plan takes one key per table, and {meta_label}'s metadata declares "
                                    f"{t} ({', '.join(mk[t.lower()][1])})")
                        e["plan"] = None
                elif t in sem_keys and _low(sem_keys[t]) != _low(cols):
                    e["why"], e["plan"] = f"not counted: another declaration in the semantic layer gives {t} the key ({', '.join(sem_keys[t])})", None
                else:
                    sem_keys[t] = list(cols)
            if e.get("plan") is None:
                e.pop("plan", None)
            entries["keys"].append(e)
    for dec in per_file:
        for e in dec["links"]:
            x = e.get("plan")
            if x is not None:
                tk = final_key(x["target"])
                ident = (x["source"].lower(), _low(x["source_cols"]), x["target"].lower())
                if not tk or sorted(_low(tk)) != sorted(_low(x["target_cols"])):
                    e["why"] = (f"not counted: the plan's key of {x['target']} is "
                                f"({', '.join(tk) if tk else 'none'}), and the relationship points at {', '.join(x['target_cols'])}")
                    e.pop("plan")
                else:
                    if _low(tk) != _low(x["target_cols"]):           # the key's order
                        order = [list(_low(x["target_cols"])).index(c) for c in _low(tk)]
                        x["source_cols"] = [x["source_cols"][i] for i in order]
                        x["target_cols"] = [x["target_cols"][i] for i in order]
                    ident = (x["source"].lower(), _low(x["source_cols"]), x["target"].lower())
                    if ident in ml:
                        e["also"] = f"the same link is declared in {meta_label}'s metadata"
                    elif ident not in given_links and not any(
                            (c["source"].lower(), _low(c["source_cols"]), c["target"].lower()) == ident for c in sem_confirmed):
                        sem_confirmed.append({k: x[k] for k in ("source", "source_cols", "target", "target_cols")})
            entries["links"].append(e)
    return {"keys": sem_keys, "confirmed": sem_confirmed, "entries": entries, "given": given, "given_links": given_links,
            "rules": {e["plan"]["table"]: e["rule"] for e in entries["keys"] if e.get("plan")},
            "link_rules": {(e["plan"]["source"], _low(e["plan"]["source_cols"]), e["plan"]["target"]): (e["rule"], e["relationship"])
                           for e in entries["links"] if e.get("plan")}}


def arguments(fd: dict, keys=None, confirmed=None) -> tuple[dict | None, list | None]:
    """The plan's keys and confirmed arguments with the semantic layer's added; the caller's own still win."""
    k = {**fd["keys"], **(keys or {})}
    c = list(fd["confirmed"]) + list(confirmed or [])
    return (k or keys), (c or confirmed)


def relabel(p, fd: dict) -> None:
    """The semantic layer's keys and links in the plan carry its rule, not K1 or confirmed (so review_plan's arguments
    never carry them as a person's own)."""
    for t, cols in fd["keys"].items():
        if t in p.keys and p.keys[t][1] == "K1" and _low(p.keys[t][0]) == _low(cols) and t.lower() not in fd["given"]:
            p.keys[t] = (p.keys[t][0], fd["rules"].get(t, RULE_PREFIX.rstrip(", ")))
    for rel in p.relationships:
        hit = fd["link_rules"].get(rel.key)
        if hit is not None and rel.rule == "confirmed" and (rel.source.lower(), _low(rel.source_cols), rel.target.lower()) not in fd["given_links"]:
            rel.rule = hit[0]
            rel.note = f"declared in the semantic layer: relationship {hit[1]} (not enforced; counted by validate_plan)"


# ------------------------------------------------------------------ counted -----------------------------------------

def status(readings: list[dict], fd: dict, validation: dict | None, not_landed: str) -> dict:
    """semantic_layer: every declaration with its declared_status from validate_plan's count, MIGKEYS1's statuses and
    words (declared.py); only what holds is offered."""
    from . import declared as dc
    counted_keys = {k["table"]: k for k in (validation or {}).get("keys") or []}
    counted_rels = {(r["source"], _low(r.get("columns") or []), r["target"]): r for r in (validation or {}).get("relationships") or []
                    if not r.get("kind")}
    not_counted = {x["id"]: x.get("evidence") for x in (validation or {}).get("not_counted") or []}
    keys, links = [], []
    for e in fd["entries"]["keys"]:
        e = dict(e)
        if "why" in e or not e.get("plan"):
            e.update(dc._not_counted(e.pop("why", "not counted")))
        elif validation is None:
            e.update(dc._not_counted(not_landed))
        elif e["plan"]["table"] in counted_keys:
            e.update(dc._key_status(counted_keys[e["plan"]["table"]]))
        else:
            e.update(dc._not_counted(dc._reason_of(not_counted, f"key:{e['plan']['table']}")))
        keys.append(e)
    for e in fd["entries"]["links"]:
        e = dict(e)
        x = e.get("plan")
        if "why" in e or not x:
            e.update(dc._not_counted(e.pop("why", "not counted")))
        elif validation is None:
            e.update(dc._not_counted(not_landed))
        else:
            hit = counted_rels.get((x["source"], _low(x["source_cols"]), x["target"]))
            e.update(dc._rel_status(hit) if hit else dc._not_counted(
                dc._reason_of(not_counted, f"rel:{x['source']}.{'+'.join(x['source_cols'])}>{x['target']}")))
            tk = counted_keys.get(x["target"])
            if e["declared_status"] == "holds" and tk is not None:
                ks = dc._key_status(tk)
                if ks["declared_status"] in ("duplicates", "nulls"):          # the one side is not one: the cardinality fails
                    e.update({"declared_status": ks["declared_status"], ks["declared_status"]: ks[ks["declared_status"]],
                              "says": f"every row finds a parent, but {x['target']} ({', '.join(x['target_cols'])}) is not "
                                      f"unique: {ks['says']}, so {e['cardinality']} does not hold"})
        links.append(e)
    tally = {s: sum(1 for e in keys + links if e["declared_status"] == s) for s in dc.STATUSES}
    findings = []
    for e in keys + links:
        if e["declared_status"] in ("duplicates", "nulls", "orphans"):
            what = (f"{e['plan']['table']} ({', '.join(e['plan']['columns'])}) {e['declared']}" if "dataset" in e
                    else f"{e['relationship']} {e['plan']['source']}({', '.join(e['plan']['source_cols'])}) -> {e['plan']['target']} "
                         f"({e['cardinality']})")
            findings.append(f"{what}: {e['declared_in']}; {e['says']}. Not offered as a {'key' if 'dataset' in e else 'relationship'}.")
    read = [r for r in readings if r.get("read")]
    files = [{k: r.get(k) for k in ("file", "sha256", "bytes", "read", "why", "format", "label", "version", "version_known",
                                    "version_note", "model") if r.get(k) is not None} for r in readings]
    defines = {"what": "what the semantic layer defines", "measures": [], "dimensions": [], "counts": {}}
    for r in read:
        for kind in ("measures", "dimensions"):
            items = r["defines"][kind]
            defines[kind] += [{"file": r["file"], **x} for x in items[:MAX_LISTED]]
            defines["counts"][kind] = defines["counts"].get(kind, 0) + len(items)
            if len(items) > MAX_LISTED:
                defines.setdefault("cut", []).append(f"{r['file']}: {kind} after the first {MAX_LISTED} are counted, not listed")
    defines["paths"] = [dict(x) for x in PATHS]
    defines["paths_note"] = PATHS_NOTE
    labels = sorted({r["label"] for r in read})
    out = {
        "says": (f"{len(readings)} semantic file(s) given, {len(read)} read ({', '.join(labels) or 'none'}): "
                 f"{len(keys)} keys and {len(links)} relationships declared, none enforced by a semantic layer. "
                 + ("Fabric counted: " + ", ".join(f"{v} {k}" for k, v in tally.items() if v) + ". " if validation is not None
                    else "Fabric has not counted them yet. ")
                 + "Only a declared key or relationship that holds in Fabric's count is offered; the others are findings."),
        "rules": sorted({rule(r["format"]) for r in read}),
        "files": files,
        "counts": tally,
        "keys": keys, "links": links,
        "offered": {"keys": [e["plan"]["table"] for e in keys if e["declared_status"] == "holds"],
                    "links": [f"{e['plan']['source']}({', '.join(e['plan']['source_cols'])}) -> {e['plan']['target']}"
                              for e in links if e["declared_status"] == "holds"]},
        "findings": findings,
        "defines": defines,
        "notes": [n for r in read for n in r.get("notes") or []] + [INFORMATIONAL],
        "sources": [dict(x) for x in SOURCES],
    }
    return out
