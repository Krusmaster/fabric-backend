"""The migration report: one file a person keeps with the delivery (round MIGREP1, 27 December 2026).

What a Snowflake or Databricks schema's move to Fabric was planned as, what mirroring does not carry, the keys and links
the source declared against what was counted, the decisions made and still open, the before/after counts, what has
been built in Fabric, and what a person does by hand. In the same form as review_plan's file (review.py): a JSON file
for machines and a short Markdown report next to it, the same bytes for the same input.

What it reuses rather than invents: migrate.plan_migration's answer (the plan, the landing per object, report["mirroring"]
and report["microsoft_routes"] with their Learn pages and read dates, the manual list, the comparison); review.build for
the decisions and open questions (the same items, ids and statuses review_plan writes, so the file's decisions can be
passed to review_plan); compare's counts as they were given. Nothing here counts, connects or reads a clock: the only
date in the file is the one the caller passes.

The sections, in order:
    1 source      the source, the schema, the export's digest (its rows as read) and the date the caller gives
    2 plan        per object the Fabric target and how it lands (mirroring, shortcut, Copy job, rebuild, manual)
    3 not carried what mirroring does not carry, each with its Learn page and the day it was read
    4 declared    the declared keys and links, each with its counted status when the plan's answer has one
                  (`declared_status`), else "not counted": never guessed from anything else
    4b semantic   MIGSEM1, only when the plan's answer has `semantic_layer` (KRUSGRAPH_MIGRATION_SEMANTIC): the
                  semantic layer's keys and relationships with their counted status, and what it defines, as text
    5 decisions   made (the Fabric target, a person's accept or reject) and open (proposed, open questions, not applied)
    6 compare     rows and totals per table and orphans per link, before and after, when given; equal counts do not
                  prove equal values
    7 built       what a build answer or verify_build says is in Fabric, when given; else "nothing built"
    8 by hand     what a person does, and what Krusgraph did not do

Behind KRUSGRAPH_MIGRATION_TOOLS on the hosted server (migration_plan's `report` argument) and in the CLI
(`fabric-backend migrate ... --migration-report DIR`); off, neither exists. Tested on the synthetic exports in
tests/fixtures/mg1/ only; not yet tried live.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

FORMAT = "krusgraph-migration-report"
VERSION = 1
NOT_COUNTED = "not counted"
NOTHING_BUILT = "nothing built"
NOT_PROVEN = ("counts and totals, not values: equal numbers do not prove that every value is equal (a row can change "
              "and another change back)")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BREAK = re.compile(r"[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]")
_TAG = re.compile(r"<(?=[A-Za-z/!?])")
ROUTES = ("mirroring", "shortcut", "copy", "rebuild", "manual")


class ReportInputError(ValueError):
    """What the caller gave for the report cannot be used: a date not YYYY-MM-DD, a decision for no item, a compare or
    build answer that is not an object."""


# ------------------------------------------------------------------ the parts ---------------------------------------

def export_digest(export) -> str:
    """sha256 of the export's rows as read ({kind: rows}, keys sorted): the same for the folder on disk and the same
    files given in a call."""
    from . import metadata as md
    from . import dbexport
    doc = dbexport.as_read(export) if dbexport.on() else None      # DBEXP1: a database export is one object, as read
    if doc is not None:
        blob = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
        return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()
    files = md.from_upload(export) if isinstance(export, dict) else md._files(Path(export))
    blob = json.dumps(files, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def route(landing: dict) -> str:
    """The one word for how an object lands: mirroring, shortcut, copy, rebuild or manual."""
    how = str(landing.get("how") or "").lower()
    if "manual" in how:
        return "manual"
    if how.startswith("mirroring"):
        return "mirroring"
    if "shortcut" in how:
        return "shortcut"
    if how.startswith("copy job"):
        return "copy"
    if how.startswith("rebuild"):
        return "rebuild"
    return "manual"


def _num(v) -> str | None:
    """A count or total as text, the same for 2100, 2100.0, "2100.00" and Decimal("2100.00"): never a float's noise."""
    if v is None or v == "":
        return None
    from .compare import _num as _number
    d = _number(v)
    if d is None:                      # not a number a report writes out: as it was given, cut to one line's length
        return str(v)[:80]
    if d == d.to_integral_value():
        return str(int(d))
    return format(d.normalize(), "f")


def _low(cols) -> tuple:
    return tuple(str(c).lower() for c in cols or [])


def _word(v) -> str:
    return str(v).replace("_", " ") if v not in (None, "") else NOT_COUNTED


def _from(x) -> tuple[str, str]:
    """(status, what was counted) from one status: a word, or an entry {declared_status|status, says|reason}."""
    if isinstance(x, dict):
        return _word(x.get("declared_status") or x.get("status") or x.get("state")), str(x.get("says") or x.get("reason") or "")
    return _word(x), ""


def _in_lists(top: dict, kind: str, entry: dict):
    """The plan's declared_status as {keys: [...], links: [...]}: the entry for this key (by table and columns, in the
    source's or Fabric's spelling) or link (by both ends and the source columns)."""
    if kind == "key":
        for x in top.get("keys") or []:
            names = {str(x.get(k, "")).lower() for k in ("table", "fabric_table") if x.get(k)}
            if entry["table"].lower() in names and _low(x.get("columns")) == _low(entry["columns"]):
                return x
        return None
    want = (entry["source"].lower(), _low(entry["source_cols"]), entry["target"].lower())
    for x in top.get("links") or []:
        for side in (x, x.get("fabric") or {}):
            if (str(side.get("source", "")).lower(), _low(side.get("source_cols")), str(side.get("target", "")).lower()) == want:
                return x
    return None


def _declared_status(entry: dict, top, item_id: str, kind: str) -> tuple[str, str]:
    """The counted status of a declared key or link and what was counted, if the plan's answer carries it: the entry's
    own `declared_status`; else the report's `declared_status`, as {keys: [...], links: [...]}, {id: status} or
    [{id, status}]. Else not counted, with nothing said."""
    if entry.get("declared_status") not in (None, ""):
        return _from(entry if isinstance(entry["declared_status"], str) else entry["declared_status"])
    if isinstance(top, dict) and ("keys" in top or "links" in top):
        hit = _in_lists(top, kind, entry)
        return _from(hit) if hit is not None else (NOT_COUNTED, "")
    if isinstance(top, dict) and top.get(item_id) not in (None, ""):
        return _from(top[item_id])
    if isinstance(top, list):
        for x in top:
            if isinstance(x, dict) and x.get("id") == item_id:
                return _from(x)
    return NOT_COUNTED, ""


def declared(r: dict) -> dict:
    from ..review import key_id, rel_id
    m, top = r["model"], r.get("declared_status")
    keys, links = [], []
    for t, k in sorted(m["keys"].items(), key=lambda kv: kv[0].lower()):
        e = {"id": key_id(t), "table": t, "columns": list(k["columns"]), "declared": k.get("declared", ""),
             "rule": k.get("rule", m["rule"])}
        e["status"], e["counted"] = _declared_status({**k, **e}, top, e["id"], "key")
        keys.append(e)
    for x in sorted(m["links"], key=lambda x: (x["source"].lower(), [c.lower() for c in x["source_cols"]], x["target"].lower())):
        e = {"id": rel_id(x["source"], x["source_cols"], x["target"]), "source": x["source"], "columns": list(x["source_cols"]),
             "target": x["target"], "target_columns": list(x["target_cols"]), "constraint": x.get("constraint") or "",
             "rule": x.get("rule", m["rule"])}
        e["status"], e["counted"] = _declared_status(x, top, e["id"], "link")
        links.append(e)
    given = top is not None or any(x["status"] != NOT_COUNTED for x in keys + links)
    out = {"provenance": m["provenance"], "keys": keys, "links": links,
           "not_applied": [{"object": x["object"], "why": x["why"]} for x in m["not_applied"]],
           "status_from": "declared_status in the plan's answer" if given else
                          "no counted status in the plan's answer: each is not counted"}
    if isinstance(top, dict) and top.get("says"):
        out["says"] = str(top["says"])
    if isinstance(top, dict) and ("offered" in top or "findings" in top or "undeclared" in top):
        out["offered"] = top.get("offered") or {"keys": [], "links": []}          # MIGKEYS1: only what held is offered
        out["findings"] = [str(x) for x in top.get("findings") or []]
        out["undeclared"] = [{k: x.get(k) for k in ("kind", "table", "columns", "source", "source_cols", "target", "rule",
                                                       "counted_status") if x.get(k) is not None}
                             for x in top.get("undeclared") or [] if isinstance(x, dict)]
    if r.get("fabric_checks"):
        out["fabric_checks"] = (r.get("fabric_checks") or {}).get("summary")
    if r.get("source_status"):                         # DBEXP1: SQL Server and PostgreSQL enforce what is enabled and trusted
        out["enforced"] = ("the source enforces those it reports enabled and trusted (convalidated); source_status in the plan "
                           "says which")
    return out


def decisions(out: dict, r: dict, given: list | None) -> tuple[dict, dict]:
    """(decisions block, the review file review.build writes for the same plan and decisions)."""
    from .. import review as _review
    p = out["plan"]
    try:
        rv = _review.build(p, p, {"platform": r["source"].lower(), "schema": r["schema"]}, decisions=given or None)
    except _review.ReviewFileError as e:
        raise ReportInputError(f"report.decisions: {e}") from None
    made = [{"id": "target", "what": f"Fabric target: {r['prefer']}", "review": "accepted", "reason": "the plan's target argument"}]
    made += [{"id": it["id"], "what": _review._what(it), "review": it["review"], "reason": it.get("reason", "")}
             for it in rv["items"] if it["review"] in ("accepted", "rejected")]
    still = [{"id": it["id"], "what": _review._what(it), "review": it["review"], "reason": it.get("reason", "")}
             for it in rv["items"] if it["review"] in ("proposed", "open")]
    still += [{"id": q["about"], "what": q["question"], "review": "open question", "reason": ""} for q in rv["open_questions"]
              if not any(q["about"] == s["id"] for s in still)]
    still += [{"id": f"not_applied:{x['object']}", "what": f"declared but not applied: {x['object']}", "review": "open",
               "reason": x["why"]} for x in r["model"]["not_applied"]]
    return {"made": made, "open": still}, rv


def comparison(r: dict, given) -> dict | None:
    """The before/after counts: plan_migration's own comparison when it made one, else migration_compare's answer the
    caller passes. Numbers as text; nothing recounted."""
    cmp = r.get("comparison")
    if cmp is None and given is not None:
        if not isinstance(given, dict):
            raise ReportInputError("report.compare: give migration_compare's answer as an object")
        if given.get("error"):
            return {"given": False, "why": f"the compare answer was an error: {given.get('error')}"}
        if not isinstance(given.get("tables"), list):
            raise ReportInputError("report.compare: migration_compare's answer has no tables list")
        cmp = given
    if cmp is None:
        return None
    tables = []
    for t in cmp.get("tables") or []:
        row = {"table": str(t.get("table")), "rows_before": _num(t.get("rows_before")), "rows_after": _num(t.get("rows_after"))}
        if t.get("missing"):
            row["missing"] = t["missing"]
        if "key" in t:
            row.update({"key": list(t["key"]), "key_duplicates_before": _num(t.get("key_duplicates_before")),
                        "key_duplicates_after": _num(t.get("key_duplicates_after")),
                        "key_nulls_before": _num(t.get("key_nulls_before")), "key_nulls_after": _num(t.get("key_nulls_after"))})
        row["totals"] = [{"column": str(s.get("column")), "before": _num(s.get("before")), "after": _num(s.get("after")),
                          "equal": _num(s.get("before")) == _num(s.get("after"))} for s in t.get("totals") or []]
        tables.append(row)
    links = [{"link": str(x.get("link")), "orphans_before": _num(x.get("orphans_before")), "orphans_after": _num(x.get("orphans_after"))}
             for x in cmp.get("links") or []]
    return {"given": True, "verdict": str(cmp.get("verdict", "")), "kept": bool(cmp.get("kept")),
            "differences": [str(d) for d in cmp.get("differences") or []], "tables": tables, "links": links, "note": NOT_PROVEN}


def built(given) -> dict:
    """What is in Fabric, as a build answer or verify_build's answer says; nothing read here."""
    if given is None:
        return {"state": NOTHING_BUILT, "items": []}
    if not isinstance(given, dict):
        raise ReportInputError("report.build: give a create tool's answer or verify_build's answer as an object")
    if isinstance(given.get("lines"), list):                       # verify_build
        items = [{"item": str(x.get("item", "")), "type": str(x.get("type", x.get("kind", ""))), "state": str(x.get("state", "")),
                  "said": str(x.get("said", ""))} for x in given["lines"] if isinstance(x, dict)]
        return {"state": "read back by verify_build", "summary": str(given.get("summary", "")), "items": items}
    if isinstance(given.get("already_built"), list):              # a create tool's answer after it succeeded
        items = [{"item": str(x.get("name", "")), "type": str(x.get("label", x.get("step", ""))), "state": "built, not read back",
                  "said": ""} for x in given["already_built"] if isinstance(x, dict)]
        return {"state": "a create answer lists it; verify_build has not read it back", "items": items}
    if given.get("dry_run") is True or given.get("would"):
        return {"state": NOTHING_BUILT, "items": [], "why": "the answer given is a dry run"}
    return {"state": NOTHING_BUILT, "items": [], "why": "the answer given names no built item"}


# ------------------------------------------------------------------ the file ----------------------------------------

def build(out: dict, export, *, date: str | None = None, decided: list | None = None, compare: dict | None = None,
          build_answer: dict | None = None) -> dict:
    """The report for plan_migration's answer `out` made from `export`. date: YYYY-MM-DD, the only date in the file.
    decided: review_plan's decisions [{"item", "review", "reason"}]. compare: migration_compare's answer, used when `out`
    has no comparison of its own. build_answer: a create tool's answer or verify_build's."""
    if date not in (None, "") and not _DATE.match(str(date)):
        raise ReportInputError(f"report.date: YYYY-MM-DD, not {date!r}")
    r = out["report"]
    dec, rv = decisions(out, r, decided)
    objects = [{"object": o["object"], "kind": o["kind"], "target": o["target"], "route": route(o["landing"]),
                "how": o["landing"]["how"], "mirroring": o["landing"].get("mirroring") or "",
                "alternative": o["landing"].get("alternative") or "", "source": o["landing"]["source"], "read": o["landing"]["read"],
                "column_findings": len(o["column_findings"]), **({"sql": o["sql"]["status"]} if "sql" in o else {})}
               for o in r["objects"]]
    routes = {w: sum(1 for o in objects if o["route"] == w) for w in ROUTES}
    by_hand = list(r["manual"]) + [s for s in (
        "Set up the landing in Fabric (mirroring, a shortcut or a Copy job, as each object's route says); Krusgraph creates none of it.",
        f"Run the source's counting query in {r['source']} and keep its result (metric,value) for the before/after comparison.",
        "Read each declared key and link that is not counted, or that does not hold, and decide whether it is a rule here.")]
    rep = {
        "format": FORMAT, "version": VERSION, "date": date or None,
        "source": {"system": r["source"], "schema": r["schema"], "export": export_digest(export),
                   "tables": r["counts"]["tables"], "views": r["counts"]["views"]},
        "plan_id": rv["plan_id"], "schema_fingerprint": rv["schema_fingerprint"], "target": r["prefer"], "dry_run": True,
        "plan": {"routes": routes, "objects": objects},
        "not_carried": [{k: x[k] for k in ("what", "carried", "source", "read")} for x in r["mirroring"]],
        "microsoft_routes": [{k: x[k] for k in ("what", "says", "source", "read")} for x in r["microsoft_routes"]],
        "declared": declared(r),
        "decisions": dec,
        "comparison": comparison(r, compare),
        "built": built(build_answer),
        "by_hand": by_hand,
        "not_done": list(r["not_done"]),
        "review_arguments": rv["arguments"],
        "note": NOT_PROVEN,
    }
    if (r.get("count_before_move") or {}).get("result") not in (None, "none"):   # DBPATH1: only when a result was given
        c = r["count_before_move"]
        rep["counted_in_source"] = {k: c[k] for k in ("result", "says", "counts", "keys", "links", "findings")}
    if r.get("semantic_layer") is not None:            # MIGSEM1: only when a semantic file was given; else as before
        items = list(rep.items())
        i = [k for k, _ in items].index("declared") + 1
        rep = dict(items[:i] + [("semantic_layer", semantic_section(r["semantic_layer"]))] + items[i:])
    return rep


def semantic_section(sl: dict) -> dict:
    """MIGSEM1: the semantic layer's keys and relationships with their counted status, and what it defines, as given."""
    def row(e: dict, kind: str) -> dict:
        x = {"kind": kind, "rule": e.get("rule", ""), "status": _word(e.get("declared_status")),
             "counted": str(e.get("says") or e.get("reason") or "")}
        if kind == "key":
            x.update({"dataset": e.get("dataset"), "table": (e.get("plan") or {}).get("table") or e.get("table"),
                      "columns": list(e.get("columns") or []), "declared": e.get("declared", "")})
        else:
            x.update({"relationship": e.get("relationship"), "from": e.get("from"), "to": e.get("to"),
                      "from_columns": list(e.get("from_columns") or []), "to_columns": list(e.get("to_columns") or []),
                      "cardinality": e.get("cardinality", "")})
        return x
    d = sl.get("defines") or {}
    return {"says": str(sl.get("says", "")), "files": list(sl.get("files") or []), "counts": dict(sl.get("counts") or {}),
            "keys": [row(e, "key") for e in sl.get("keys") or []], "links": [row(e, "relationship") for e in sl.get("links") or []],
            "offered": sl.get("offered") or {"keys": [], "links": []}, "findings": [str(x) for x in sl.get("findings") or []],
            "defines": {"measures": list(d.get("measures") or []), "dimensions": list(d.get("dimensions") or []),
                        "counts": dict(d.get("counts") or {}), "paths": list(d.get("paths") or []),
                        "paths_note": str(d.get("paths_note", ""))},
            **({"model": {k: v for k, v in sl["model"].items() if k not in ("parts", "use")}} if sl.get("model") else {}),   # OSSMIG1
            "notes": [str(x) for x in sl.get("notes") or []]}


def _semantic_md(s: dict) -> list[str]:
    L = ["## 4b. The semantic layer against what was counted", "", s["says"], "",
         "| File | Format | Version | Read |", "| --- | --- | --- | --- |"]
    L += [f"| {_cell(f.get('file'))} | {_cell(f.get('label'))} | {_cell(f.get('version'))} | "
          f"{'yes' if f.get('read') and f.get('version_known', True) else _cell(f.get('why'))} |" for f in s["files"]]
    L += ["", "| Declared | Rule | Status | Counted |", "| --- | --- | --- | --- |"]
    L += [f"| key of {_cell(k['table'] or k['dataset'])}: {_cell(' + '.join(k['columns']))} ({_cell(k['declared'])}) | {k['rule']} | "
          f"{k['status']} | {_cell(k['counted'])} |" for k in s["keys"]]
    L += [f"| {_cell(x['relationship'])}: {_cell(x['from'])}.{_cell('+'.join(x['from_columns']) or ' ').strip()} → {_cell(x['to'])}.{_cell('+'.join(x['to_columns']) or ' ').strip()} "
          f"({_cell(x['cardinality'])}) | {x['rule']} | {x['status']} | {_cell(x['counted'])} |" for x in s["links"]]
    if not s["keys"] and not s["links"]:
        L.append("| none declared | - | - | - |")
    if s["findings"]:
        L += ["", "Findings (declared in the semantic layer, and the count disagrees; not offered):", ""] + [f"- {_cell(x)}" for x in s["findings"]]
    d = s["defines"]
    L += ["", f"What the semantic layer defines: {d['counts'].get('measures', 0)} measures and "
              f"{d['counts'].get('dimensions', 0)} dimensions or fields, as text (the JSON file lists them under "
              "`semantic_layer.defines`).", ""]
    L += ["| Measure | Dataset | Expression |", "| --- | --- | --- |"]
    L += [f"| {_cell(x['name'])} | {_cell(x.get('dataset'))} | `{_code(x['expression'])}` |" for x in d["measures"][:50]] or ["| - | - | - |"]
    if s.get("model"):                                 # OSSMIG1: what reaches a semantic model draft, and what does not
        m = s["model"]
        L += ["", m["says"], "", "| Metric | In the draft | Why, or its DAX |", "| --- | --- | --- |"]
        L += [f"| {_cell(x['metric'])} | yes | `{_code(x['dax'])}` |" for x in m.get("measures") or []]
        L += [f"| {_cell(x['metric'])} | no | {_cell(x['why'])} |" for x in m.get("metrics_not_in_it") or []]
        L += [f"| relationship {_cell(x['relationship'])} | no | {_cell(x['why'])} |" for x in m.get("links_not_in_it") or []]
        L += ["", "Not in a semantic layer's file, so not moved by it: " + ", ".join(m["does_not_follow"]) + "."]
    L += ["", d["paths_note"], ""] + [f"- {x['path']}: {x['says']} ({x['source']}, read {x['read']})." for x in d["paths"]]
    return L + [""]


def _cell(v) -> str:
    """Text from the export or a caller's answer in one table cell or list line: no cell or line break, and neither HTML
    nor a link or picture (a name like `a](https://...` stays text)."""
    s = ("-" if v in (None, "") else str(v)).replace("|", "/")
    return _TAG.sub("&lt;", _BREAK.sub(" ", s)).replace("](", "] (")


def _code(v) -> str:
    """The same inside backticks: a backtick in the text would end them."""
    return _cell(v).replace("`", "'")


def markdown(rep: dict) -> str:
    """The report to read: eight sections, the same text for the same file."""
    s, d = rep["source"], rep["declared"]
    L = [f"# Migration report: {s['system']} schema {_cell(s['schema'])} to Fabric", "",
         f"Date: {rep['date'] or 'not given'}. Plan `{rep['plan_id']}`, schema fingerprint `{rep['schema_fingerprint']}`. "
         "A dry run: Krusgraph created nothing and connected to no source.", ""]
    L += ["## 1. Source", "", f"- Source: {s['system']}, schema {_cell(s['schema'])}: {s['tables']} tables, {s['views']} views.",
          f"- Export: `{s['export']}` (its rows as read).", f"- Fabric target: {rep['target']}.", ""]
    L += ["## 2. Plan", "", "Routes: " + ", ".join(f"{w} {n}" for w, n in rep["plan"]["routes"].items() if n) + ".", "",
          "| Object | Kind | Target | Route | How | Alternative | Read |", "| --- | --- | --- | --- | --- | --- | --- |"]
    L += [f"| {_cell(o['object'])} | {_cell(o['kind'])} | {_cell(o['target'])} | {o['route']} | {_cell(o['how'])}"
          f"{' (SQL: ' + o['sql'] + ')' if o.get('sql') else ''} | {_cell(o['alternative'])} | {o['read']} |" for o in rep["plan"]["objects"]]
    L += ["", "Each row's page is in the JSON file (`plan.objects[].source`)."]
    L += ["", "## 3. What mirroring does not carry", "", "| What | Carried | Source | Read |", "| --- | --- | --- | --- |"]
    L += [f"| {_cell(x['what'])} | {_cell(x['carried'])} | {x['source']} | {x['read']} |" for x in rep["not_carried"]]
    L += ["", "Microsoft's own routes:", ""] + [f"- {x['what']}: {x['says']} ({x['source']}, read {x['read']})."
                                                 for x in rep["microsoft_routes"]]
    L += ["", "## 4. Declared keys and relationships against what was counted", "",
          f"Provenance: {d['provenance']}; {d.get('enforced', 'the source does not enforce them')}. Status: {d['status_from']}.", "",
          *([d["says"], ""] if d.get("says") else []),
          "| Declared | Rule | Status | Counted |", "| --- | --- | --- | --- |"]
    L += [f"| key of {_cell(k['table'])}: {_cell(' + '.join(k['columns']))} ({k['declared']}) | {k['rule']} | {k['status']} | {_cell(k['counted'])} |"
          for k in d["keys"]]
    L += [f"| {_cell(x['source'])}.{_cell('+'.join(x['columns']))} → {_cell(x['target'])}.{_cell('+'.join(x['target_columns']))}"
          f"{' (' + _cell(x['constraint']) + ')' if x['constraint'] else ''} | {x['rule']} | {x['status']} | {_cell(x['counted'])} |"
          for x in d["links"]]
    if not d["keys"] and not d["links"]:
        L.append("| none declared | - | - | - |")
    if d.get("findings"):
        L += ["", "Findings (declared, and the count disagrees):", ""] + [f"- {_cell(x)}" for x in d["findings"]]
    if d.get("undeclared"):
        L += ["", f"Not declared by the source, found by Krusgraph's rules: {len(d['undeclared'])} "
                  f"(listed in the JSON file under `declared.undeclared`)."]
    if d.get("fabric_checks"):
        L += ["", f"Checks on the Fabric side (validate_plan, said apart from the status above): {str(d['fabric_checks']).rstrip('.')}."]
    if rep.get("counted_in_source"):                   # DBPATH1
        c = rep["counted_in_source"]
        L += ["", "Counted in the source before the move (a script the customer ran; Fabric's own count above is separate): "
              + c["says"], "", "| Key or link | In the source |", "| --- | --- |"]
        L += [f"| key of {_cell(e['table'])}: {_cell(' + '.join(e['columns']))} | {_cell(e['says'])} |" for e in c["keys"]]
        L += [f"| {_cell(e['source'])}.{_cell('+'.join(e['source_cols']))} → {_cell(e['target'])} | {_cell(e['says'])} |" for e in c["links"]]
        L += [""] + [f"- {_cell(x)}" for x in c["findings"]] if c["findings"] else []
    if rep.get("semantic_layer") is not None:          # MIGSEM1
        L += [""] + _semantic_md(rep["semantic_layer"])[:-1]
    L += ["", "## 5. Decisions", "", "Made:", ""] + [f"- {_cell(x['what'])}: {x['review']}" + (f" ({_cell(x['reason'])})" if x["reason"] else "")
                                                     for x in rep["decisions"]["made"]]
    L += ["", "Still open:", ""] + ([(f"- Question: {_cell(x['what'])}" if x["review"] == "open question" else
                                      f"- {_cell(x['what'])}: {x['review']}" + (f" ({_cell(x['reason'])})" if x["reason"] else ""))
                                     for x in rep["decisions"]["open"]] or ["- Nothing open."])
    L += ["", "## 6. Before and after", ""]
    c = rep["comparison"]
    if c is None:
        L.append("Not counted: no before/after counts were given (migration_compare gives them after landing).")
    elif not c["given"]:
        L.append(f"Not counted: {_cell(c['why'])}.")
    else:
        L += [f"**{_cell(c['verdict'])}.** {c['note']}.", "", "| Table | Rows before | Rows after | Totals before → after |",
              "| --- | --- | --- | --- |"]
        for t in c["tables"]:
            tot = "; ".join(f"{x['column']} {_cell(x['before'])} → {_cell(x['after'])}" for x in t["totals"]) or "-"
            if t.get("missing"):
                tot = f"not on the {_cell(t['missing'])} side"
            L.append(f"| {_cell(t['table'])} | {_cell(t['rows_before'])} | {_cell(t['rows_after'])} | {_cell(tot)} |")
        if c["links"]:
            L += ["", "| Link | Orphans before | Orphans after |", "| --- | --- | --- |"]
            L += [f"| {_cell(x['link'])} | {_cell(x['orphans_before'])} | {_cell(x['orphans_after'])} |" for x in c["links"]]
        if c["differences"]:
            L += ["", "Differences:", ""] + [f"- {_cell(x)}" for x in c["differences"]]
    L += ["", "## 7. Built in Fabric", ""]
    b = rep["built"]
    if not b["items"]:
        L.append(f"Nothing built" + (f": {b['why']}." if b.get("why") else "."))
    else:
        L += [f"{b['state'][0].upper()}{b['state'][1:]}." + (f" {_cell(b['summary'])}" if b.get("summary") else ""), "",
              "| Item | Type | State |", "| --- | --- | --- |"]
        L += [f"| {_cell(x['item'])} | {_cell(x['type'])} | {_cell(x['state'])} |" for x in b["items"]]
    L += ["", "## 8. What a person does by hand", ""] + [f"- {_cell(x)}" for x in rep["by_hand"]]
    L += ["", "What Krusgraph does not do:", ""] + [f"- {x}" for x in rep["not_done"]]
    L += ["", "To carry the decisions on, pass `review_arguments` (`keys`, `confirmed`) to the other tools, or the "
              "decisions to review_plan.", ""]
    return "\n".join(L)


def _slug(s: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in str(s).lower()).strip("-") or "schema"


def file_name(rep: dict) -> str:
    return f"krusgraph-migration.{_slug(rep['source']['system'])}.{_slug(rep['source']['schema'])}.json"


def dumps(rep: dict) -> str:
    """The JSON file's text: the same bytes for the same report."""
    return json.dumps(rep, indent=1, ensure_ascii=False, default=str) + "\n"


def summary(rep: dict) -> str:
    d, c, b = rep["declared"], rep["comparison"], rep["built"]
    counted = sum(1 for x in d["keys"] + d["links"] if x["status"] != NOT_COUNTED)
    return (f"{rep['source']['system']} schema {rep['source']['schema']}: {len(rep['plan']['objects'])} objects; "
            f"{len(d['keys'])} declared keys and {len(d['links'])} declared links, {counted} with a counted status; "
            f"{len(rep['decisions']['open'])} decisions open; before/after: "
            + ("not counted" if not c or not c.get("given") else c["verdict"]) + f"; built: {b['state'] if not b['items'] else len(b['items'])}.")


def answer(rep: dict) -> dict:
    """The hosted tool's answer: the file to save, its name, the Markdown report and its name."""
    name = file_name(rep)
    return {"file_name": name, "summary": summary(rep), "report_json": rep, "report_file_name": name[:-5] + ".md",
            "report": markdown(rep), "dry_run": True,
            "note": "Nothing was created or changed anywhere. Save report_json as file_name and the report next to it."}


def write(rep: dict, folder) -> tuple[Path, Path]:
    """Both files into `folder` (made if missing): (json path, markdown path)."""
    d = Path(folder)
    d.mkdir(parents=True, exist_ok=True)
    j, m = d / file_name(rep), d / (file_name(rep)[:-5] + ".md")
    j.write_text(dumps(rep), encoding="utf-8")
    m.write_text(markdown(rep), encoding="utf-8")
    return j, m
