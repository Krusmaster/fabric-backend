"""Round MIGDL1 (round 1 of 2): what blocks moving an Import semantic model to Direct Lake. Read-only, by fixed rules.

The model is read from its TMDL definition, the same files compare_semantic_model reads (model_compare.from_tmdl for
tables, sources, columns, measures and relationships; dax_refs.Model for what each measure uses). A small line scan
here adds what from_tmdl does not keep: each partition's kind and source text, calculation groups, hierarchies, the
auto date/time annotations and a relationship's joinOnDateBehavior.

Every table gets one verdict:

- straight_over: a plan table of the lakehouse holds it, and nothing below applies (a calculation group or a
  calculated table that names no model table also stays as it is);
- to_redo: a calculated column (DL1), a calculated table that reads model tables (DL2), a Power Query transformation
  in its partition (DL3), an auto date/time table (DL4), a binary column (DL5), a column the lakehouse table does not
  have (DL9);
- missing_from_lakehouse: no plan table matches it (DL8), by model_compare.map_tables.

Relationship details (DL4 date part only, DL6 data types) and hierarchies (DL7) are listed too. Measures are listed as
they are, each with a flag when it uses a table that is being redone or missing, with the path through dax_refs.

The rules and their Microsoft Learn pages are RULES below and docs/DIRECT-LAKE-MOVE.md. The target is Direct Lake on
SQL, the form semantic_model_draft writes; each rule also says what Learn states for Direct Lake on OneLake.

No row values: the answer holds names, kinds and Power Query function names, never a string, number or expression
text from the model (a filter step or a measure may hold a literal value). Nothing here talks to Fabric.
"""
from __future__ import annotations

import os
import re

from . import dax_refs as _dax
from . import model_compare as _mc

FLAG = "KRUSGRAPH_DIRECT_LAKE_MOVE"      # the tool is registered only when the operator sets it (off by default)
_ON = {"1", "true", "yes", "on"}

OVERVIEW = "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview"
DEVELOP = "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-develop"
AUTO_DATE = "https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-auto-date-time"
LIMITS = OVERVIEW + "#considerations-and-limitations"

# rule -> what Learn states (read 22 December 2026; the overview and develop pages were last updated 25 November 2026,
# the auto date/time page 28 February 2025). `onelake` is what the same page says for Direct Lake on OneLake.
RULES = {
    "DL1": {"rule": "Calculated columns on Direct Lake tables are not supported on Direct Lake on SQL.",
            "onelake": "Supported with User Context only. Learn does not say on that page what User Context only "
                       "allows, so this report does not judge it.",
            "learn": LIMITS},
    "DL2": {"rule": "Calculated tables that reference Direct Lake columns or tables are not supported on Direct Lake on "
                    "SQL. Calculated tables that reference none, including calculation groups, what-if parameters and "
                    "field parameters, are supported.",
            "onelake": "Calculated tables that reference Direct Lake tables are supported as a preview.",
            "learn": LIMITS},
    "DL3": {"rule": "A Direct Lake partition reads a table of the source item through a shared expression (mode "
                    "directLake); data preparation is done in the lake, upstream, while Import mode supports data "
                    "preparation with Power Query defined in the model.",
            "onelake": "The same.",
            "learn": DEVELOP + "#direct-lake-model-metadata"},
    "DL4": {"rule": "Power BI Desktop's auto date/time makes a hidden calculated table for each date column, which "
                    "DAX cannot reference directly. Auto date/time relationships on only the date part of a datetime "
                    "column are not supported on Direct Lake on SQL; marking a date table of your own and relating "
                    "date columns is supported.",
            "onelake": "Auto date/time relationships on the date part are supported.",
            "learn": AUTO_DATE + "#how-it-works"},
    "DL5": {"rule": "Direct Lake tables do not support complex Delta column types, nor the Binary and GUID semantic "
                    "types; convert them to strings or other supported types.",
            "onelake": "The same.",
            "learn": LIMITS},
    "DL6": {"rule": "Table relationships require the data types of the related columns to match.",
            "onelake": "The same.",
            "learn": LIMITS},
    "DL7": {"rule": "User-defined hierarchies on Direct Lake tables are not supported in Analyze in Excel and other "
                    "MDX clients; hierarchies on Import tables are. Learn states this for MDX clients only, so for "
                    "Power BI reports this report does not count a hierarchy as a blocker.",
            "onelake": "The same.",
            "learn": LIMITS},
    "DL8": {"rule": "Direct Lake reads Delta tables of Fabric items (Direct Lake on SQL: a single supported Fabric data "
                    "source with a SQL analytics endpoint). A table that is not in the source has to land there first.",
            "onelake": "One or more Fabric items whose OneLake storage resolves to Delta tables, natively or through "
                       "shortcuts.",
            "learn": OVERVIEW + "#compare-storage-mode-capabilities"},
    "DL9": {"rule": "A Direct Lake column reads a column of the Delta table (sourceColumn). A column the source table "
                    "does not have, for example one a Power Query step renamed or added, has to exist there first or "
                    "be dropped.",
            "onelake": "The same.",
            "learn": DEVELOP + "#model-tables"},
}

NOT_CHECKED = [
    {"what": "One-side columns of relationships must hold unique values; queries fail on duplicates (Learn).",
     "how": "validate_plan counts the keys and references against the rows.", "learn": LIMITS},
    {"what": "String values are limited to 32,764 characters and NaN is not supported (Learn).",
     "how": "These are values, which this report does not read.", "learn": LIMITS},
    {"what": "Row-level security, the capacity's guardrails and the region of the source workspace (Learn).",
     "how": "Not read from the TMDL here.", "learn": LIMITS},
    {"what": "Whether queries fall back to DirectQuery after the build.",
     "how": "Round OPS1 (pull request 513, not merged yet) adds that check after a build in keep_fresh.py.", "learn": OVERVIEW},
]

NEXT = ("Round 2 (not built): a Direct Lake model draft from the tables that move straight over, and a draft that "
        "compares three numbers between the Import model and the Direct Lake draft. Nothing is created in round 1.")


def on(environ=None) -> bool:
    """KRUSGRAPH_DIRECT_LAKE_MOVE: register directlake_move_draft. Read at import."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


# ------------------------------------------------------------------ what from_tmdl does not keep -------------------

_LINE = re.compile(r"^(\t*)([A-Za-z]+)\b\s*(.*)$")
_AUTO_PREFIX = ("localdatetable_", "datetabletemplate_")
_AUTO_ANNOTATIONS = {"__pbi_localdatetable", "__pbi_templatedatetable"}


def scan_extras(parts: dict[str, str]) -> dict:
    """{"tables": {name: {...}}, "relationships": {name: {...}}}: per table its partitions (name, kind, mode, source
    text), calculation group, hierarchies, annotation names and columns with an auto date/time variation; per
    relationship its joinOnDateBehavior. Lines are read, nothing is executed."""
    tables: dict[str, dict] = {}
    rels: dict[str, dict] = {}
    for path in sorted(parts):
        if not path.endswith(".tmdl"):
            continue
        table = rel = column = partition = None
        in_source = fenced = False
        for raw in parts[path].splitlines():
            if not raw.strip():
                if in_source and partition is not None:
                    partition["source"].append("")
                continue
            depth = len(raw) - len(raw.lstrip("\t"))
            text = raw.strip()
            if fenced:
                if text.startswith("```"):
                    fenced = in_source = False
                else:
                    partition["source"].append(text)
                continue
            if in_source and depth >= 3:
                partition["source"].append(text)
                continue
            in_source = False
            m = _LINE.match(raw)
            word, rest = (m.group(2), m.group(3)) if m else ("", "")
            if depth == 0:
                table = rel = column = partition = None
                if word == "table":
                    name = _mc._name_and_rest(rest)[0]
                    table = tables.setdefault(name, {"partitions": [], "calculation_group": False, "hierarchies": [],
                                                     "annotations": set(), "variations": []})
                elif word == "relationship":
                    rel = rels.setdefault(rest.strip(), {"join_on_date": None})
                continue
            if rel is not None and depth == 1 and word == "joinOnDateBehavior":
                rel["join_on_date"] = rest.lstrip(":").strip()
                continue
            if table is None:
                continue
            if depth == 1:
                column = partition = None
                if word == "calculationGroup":
                    table["calculation_group"] = True
                elif word == "hierarchy":
                    table["hierarchies"].append(_mc._name_and_rest(rest)[0])
                elif word == "annotation":
                    table["annotations"].add(_mc._name_and_rest(rest)[0].lower())
                elif word == "column":
                    column = _mc._name_and_rest(rest)[0]
                elif word == "partition":
                    name, kind = _mc._name_and_rest(rest)
                    partition = {"name": name, "kind": kind.lstrip("=").strip().lower(), "mode": None, "source": []}
                    table["partitions"].append(partition)
                continue
            if partition is not None and depth == 2:
                if word == "mode":
                    partition["mode"] = rest.lstrip(":").strip()
                elif word == "source":
                    body = rest.lstrip("=").strip() if rest.lstrip().startswith("=") else ""
                    in_source = True
                    if body.startswith("```"):
                        fenced = not body[3:].rstrip().endswith("```") or body.strip() == "```"
                        body = body[3:].rstrip("`").strip()
                    if body:
                        partition["source"].append(body)
                continue
            if column is not None and depth == 3 and word == "defaultHierarchy":
                target = _mc.split_column_ref(rest.lstrip(":").strip())[0]       # Table.'Date Hierarchy' -> Table
                table["variations"].append((column, target))
    for t in tables.values():
        for p in t["partitions"]:
            p["source"] = "\n".join(p["source"]).strip()
    return {"tables": tables, "relationships": rels}


# ------------------------------------------------------------------ Power Query and DAX, by names only -------------

_M_STRING = re.compile(r'"(?:[^"]|"")*"')
_M_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
_M_CALL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)\s*\(")
# A call in one of these libraries changes rows or columns; any other dotted call (Sql.Database, Lakehouse.Contents,
# Excel.Workbook ...) is a connector or a file reader and only says where the rows come from.
_TRANSFORM_NS = {"Table", "List", "Text", "Number", "Date", "DateTime", "DateTimeZone", "Duration", "Time", "Record",
                 "Value", "Splitter", "Combiner", "Replacer", "Comparer", "Expression", "Function", "Logical", "Int64",
                 "Byte", "Currency", "Decimal", "Double", "Percentage", "Single", "Int8", "Int16", "Int32", "Character"}
# Steps that only rename, choose, order or type columns: the Direct Lake model can name and leave out columns itself,
# and the types come from the Delta table.
_SHAPE = {"Table.TransformColumnTypes", "Table.RenameColumns", "Table.SelectColumns", "Table.RemoveColumns",
          "Table.ReorderColumns"}


def m_steps(source: str) -> dict:
    """The function names a Power Query expression calls, strings and comments removed first: connectors (where the
    rows come from) and transformations (what changes them), sorted. No literal is kept."""
    text = _M_COMMENT.sub(" ", _M_STRING.sub('""', source or ""))
    calls = sorted(set(_M_CALL.findall(text)))
    transforms = [c for c in calls if c.split(".")[0] in _TRANSFORM_NS]
    return {"connectors": [c for c in calls if c not in transforms], "transformations": transforms,
            "shape_only": bool(transforms) and all(c in _SHAPE for c in transforms)}


_NAMEOF = re.compile(r"\bNAMEOF\s*\(", re.I)


def _without_nameof(expr: str) -> str:
    """Field parameters name columns with NAMEOF(...); Learn counts those tables as not referencing Direct Lake tables."""
    out, i = [], 0
    for m in _NAMEOF.finditer(expr):
        if m.start() < i:
            continue
        out.append(expr[i:m.start()])
        j, level = m.end(), 1
        while j < len(expr) and level:
            level += {"(": 1, ")": -1}.get(expr[j], 0)
            j += 1
        out.append('""')
        i = j
    return "".join(out) + expr[i:]


def dax_tables(expr: str, model_tables: set[str]) -> tuple[list[str], bool]:
    """The model tables a calculated table's DAX names (case-insensitive), and whether it calls CALENDARAUTO (which
    reads every date column of the model)."""
    s = _dax.scan(_without_nameof(expr or ""))
    low = {t.lower(): t for t in model_tables}
    named = {low[n.lower()] for n in s["tables"] + s["bare"] + [t for t, _ in s["qualified"]] if n.lower() in low}
    return sorted(named), bool(re.search(r"\bCALENDARAUTO\s*\(", expr or "", re.I))


# ------------------------------------------------------------------ the report -------------------------------------

def _reason(rule: str, kind: str, obj: str, what: str, **extra) -> dict:
    return {"rule": rule, "kind": kind, "object": obj, "what": what, **extra}


def _is_auto_date(name: str, extra: dict) -> bool:
    return name.lower().startswith(_AUTO_PREFIX) or bool(extra.get("annotations", set()) & _AUTO_ANNOTATIONS)


def report(plan, parts: dict[str, str]) -> dict:
    """What blocks moving the model in `parts` ({path: TMDL text}) to Direct Lake on the plan's source."""
    model = _mc.from_tmdl(parts)
    extras = scan_extras(parts)
    tmap = _mc.map_tables(plan, model)
    names = set(model["tables"])
    auto = {n for n in names if _is_auto_date(n, extras["tables"].get(n, {}))}
    out_tables = []
    for name in sorted(names):
        t = model["tables"][name]
        x = extras["tables"].get(name, {"partitions": [], "calculation_group": False, "hierarchies": [], "annotations": set(),
                                        "variations": []})
        reasons, notes = [], []
        modes = sorted({str(p.get("mode") or "").strip() for p in x["partitions"] if p.get("mode")})
        kinds = sorted({p["kind"] for p in x["partitions"] if p["kind"]})
        verdict = None
        if name in auto:
            reasons.append(_reason("DL4", "auto_date_time_table", name,
                                   "An auto date/time table: turn auto date/time off for the file (Learn: that removes these "
                                   "tables) and mark a date table of your own as the date table."))
            verdict = "to_redo"
        elif x["calculation_group"]:
            notes.append({"rule": "DL2", "what": "A calculation group: it stays as it is."})
            verdict = "straight_over"
        elif "calculated" in kinds:
            src = "\n".join(p["source"] for p in x["partitions"] if p["kind"] == "calculated")
            refs, auto_cal = dax_tables(src, names - {name})
            if refs or auto_cal:
                what = ("A calculated table that reads " + ", ".join(refs) if refs else "A calculated table") + \
                       (" (CALENDARAUTO reads every date column of the model)" if auto_cal else "") + \
                       ": rebuild it as a table in the lakehouse, or keep it in an Import model."
                reasons.append(_reason("DL2", "calculated_table", name, what, reads=refs))
                verdict = "to_redo"
            else:
                notes.append({"rule": "DL2", "what": "A calculated table that names no model table: it stays a calculated "
                                                     "table (Import)."})
                verdict = "straight_over"
        plan_table = tmap.get(name) if verdict is None else None
        if verdict is None:
            for p in x["partitions"]:
                if p["kind"] != "m":
                    continue
                steps = m_steps(p["source"])
                if steps["transformations"]:
                    what = ("Power Query steps that only rename, choose or type columns: name and leave out the columns in the "
                            "Direct Lake model, and check the Delta table's types." if steps["shape_only"] else
                            "Power Query steps that change rows or columns: do them upstream (a notebook or a table in the "
                            "lakehouse); a SQL view falls back to DirectQuery on Direct Lake on SQL.")
                    reasons.append(_reason("DL3", "power_query", f"partition {p['name']}", what,
                                           steps=steps["transformations"], shape_only=steps["shape_only"]))
            for cname, c in sorted(t["columns"].items()):
                if c.get("calculated"):
                    reasons.append(_reason("DL1", "calculated_column", _dax.dax_column(name, cname),
                                           "A calculated column: compute it in the lakehouse table, or as a measure."))
                elif str(c.get("data_type") or "").lower() == "binary":
                    reasons.append(_reason("DL5", "binary_column", _dax.dax_column(name, cname),
                                           "A binary column: convert it in the lakehouse or leave it out."))
                elif plan_table and _mc._column(plan, plan_table, t, cname) is None:
                    reasons.append(_reason("DL9", "column_not_in_lakehouse", _dax.dax_column(name, cname),
                                           f"{plan_table} has no column {c.get('source_column') or cname}.",
                                           source_column=c.get("source_column") or cname))
            for col, target in sorted(x["variations"]):
                if target in auto:
                    notes.append({"rule": "DL4", "what": f"{_dax.dax_column(name, col)} uses the auto date/time table {target}."})
            if plan_table is None:
                reasons.insert(0, _reason("DL8", "not_in_lakehouse", name,
                                          "No table of the source matches it (by its partition's source table, its name, or its "
                                          "name without dim_/fact_ in singular or plural): land it in the lakehouse first."))
                verdict = "missing_from_lakehouse"
            else:
                verdict = "to_redo" if reasons else "straight_over"
        for h in sorted(x["hierarchies"]) if name not in auto else []:
            notes.append({"rule": "DL7", "what": f"Hierarchy {h}: Analyze in Excel and other MDX clients do not see it on a "
                                                 "Direct Lake table; Power BI reports do."})
        if any(m.lower() == "directlake" for m in modes):
            notes.append({"rule": "DL3", "what": "Already a Direct Lake partition."})
        reasons.sort(key=lambda r: (r["rule"], r["object"]))
        out_tables.append({"table": name, "verdict": verdict, "plan_table": plan_table, "partition": {"kind": kinds, "mode": modes},
                           "reasons": reasons, "notes": notes})
    by_name = {t["table"]: t for t in out_tables}
    blocked = sorted(n for n, t in by_name.items() if t["verdict"] != "straight_over")

    # relationships: a detail Direct Lake does not take, or an end on a table that does not move straight over
    cols = {(n, c): str(col.get("data_type") or "").lower() for n, t in model["tables"].items() for c, col in t["columns"].items()}
    rel_out = []
    for r in sorted(model["relationships"], key=lambda r: (r["from_table"], r["from_column"], r["to_table"], r["to_column"])):
        frm, to = _dax.dax_column(r["from_table"], r["from_column"]), _dax.dax_column(r["to_table"], r["to_column"])
        why = []
        jod = (extras["relationships"].get(r.get("name") or "", {}) or {}).get("join_on_date")
        if str(jod or "").lower() == "datepartonly":
            why.append({"rule": "DL4", "what": "Joins on the date part of a datetime column (joinOnDateBehavior: datePartOnly)."})
        a, b = cols.get((r["from_table"], r["from_column"]), ""), cols.get((r["to_table"], r["to_column"]), "")
        if a and b and a != b:
            why.append({"rule": "DL6", "what": f"The data types differ ({a} and {b})."})
        ends = sorted({r["from_table"], r["to_table"]} & set(blocked))
        if why or ends:
            rel_out.append({"from": frm, "to": to, "active": r["active"], "why": why,
                            "ends_not_straight_over": [{"table": e, "verdict": by_name[e]["verdict"]} for e in ends]})

    # measures: as they are, flagged when they use a table being redone or missing (dax_refs, with the path)
    usage = _dax.Model(parts)
    flags: dict[tuple[str, str], list[dict]] = {}
    for tname in blocked:
        u = usage.table_usage(tname)
        for mm in u["measures"]:
            why = (f"lives on {tname}, which is {by_name[tname]['verdict'].replace('_', ' ')}" if mm.get("defined_on_the_table") and len(mm["path"]) <= 2
                   else f"uses {tname} ({by_name[tname]['verdict'].replace('_', ' ')})")
            flags.setdefault((mm["table"], mm["name"]), []).append({"table": tname, "why": why, "path": mm["path"]})
        for mm in u["could_not_be_read"]:
            if mm["object"] == "measure":
                flags.setdefault((mm["table"], mm["name"]), []).append({"table": tname, "why": "could not be read: " + mm["why"],
                                                                        "path": []})
    measures = []
    for tname in sorted(names):
        for mname in sorted(model["tables"][tname]["measures"]):
            f = sorted(flags.get((tname, mname), []), key=lambda x: (x["table"], x["why"]))
            seen, uniq = set(), []
            for item in f:
                k = (item["table"], item["why"])
                if k not in seen:
                    seen.add(k)
                    uniq.append(item)
            measures.append({"table": tname, "measure": mname, "moves": "unchanged", "flags": uniq})

    counts = {v: sum(1 for t in out_tables if t["verdict"] == v) for v in ("straight_over", "to_redo", "missing_from_lakehouse")}
    used = sorted({r["rule"] for t in out_tables for r in t["reasons"] + t["notes"]} |
                  {w["rule"] for r in rel_out for w in r["why"]})
    return {
        "summary": {"tables": len(out_tables), **counts, "relationships_listed": len(rel_out), "measures": len(measures),
                    "measures_flagged": sum(1 for m in measures if m["flags"])},
        "target": ("Direct Lake on SQL, the form semantic_model_draft writes; each rule says what Microsoft Learn states for "
                   "Direct Lake on OneLake"),
        "tables": out_tables,
        "relationships": rel_out,
        "measures": measures,
        "rules": {k: RULES[k] for k in used},
        "not_checked": NOT_CHECKED,
        "next": NEXT,
    }
