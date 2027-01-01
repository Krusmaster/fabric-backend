"""Round MIGHOST1 (27 December 2026): the Snowflake or Databricks migration plan and the before/after comparison as
hosted tools, behind KRUSGRAPH_MIGRATION_TOOLS (off by default).

The local server and the CLI have plan_migration (fabric_backend/migrate/, round MG1): it reads the source's exported
metadata from a folder on the machine. The hosted server reads no folder, so here the export is given in the call, as
{file name: CSV text} (or JSON rows), the same files docs/MIGRATE-DATABRICKS-SNOWFLAKE.md section 2 asks for. Both
tools run migrate.plan_migration itself, so the plan, the counting queries and the comparison are the same code as
the local tool's; this module only checks what the call gives and shapes the answer.

    migration_plan     the export -> per object the Fabric target and how it lands, what does not carry over, the
                       declared keys and links as candidates ("declared, not counted"), the counting query for the
                       source and the next steps. Reads nothing in Fabric; creates nothing anywhere (dry run only).
    migration_compare  the export and the "before" result (metric,value CSV of the source's counting query) -> the
                       same counts on the landed tables in Fabric, read with the signed-in user's own token over the
                       read route validate_plan uses, and the differences. Only counts and sums leave either side.

    migration_plan(report={...}) (round MIGREP1) the migration report instead of the plan (migrate/report.py): the JSON
                       file and the Markdown next to it, with migration_compare's and verify_build's answers if given.

    MIGSEM1 (KRUSGRAPH_MIGRATION_SEMANTIC, off by default): a semantic-layer file in `export` (.yaml or .yml, or YAML
                       text that starts as one) is taken out and read by migrate/semantic.py; both answers then carry
                       `semantic_layer`. The listing is unchanged: no new argument.

    DBPATH1 (KRUSGRAPH_DB_EXPORT, off by default): the export of SQL Server or PostgreSQL may come with the result of its
                       counting script as a second file, {"krusgraph-export.json": ..., "krusgraph-counts.txt": ...};
                       migration_plan then says per key and link: holds, broken or not counted (migrate/dbcount.py).

Equal counts do not prove equal values: a row can change and another change back. Both answers say so.

What is never done: no connection to Snowflake or Databricks; nothing is written in Fabric; nothing is kept after the
call; an export over MAX_EXPORT_BYTES or a before-result over MAX_BEFORE_BYTES is refused unread.
"""
from __future__ import annotations

import csv
import json
import os

ENV = "KRUSGRAPH_MIGRATION_TOOLS"
_ON = ("1", "true", "yes", "on")
TOOLS = ("migration_plan", "migration_compare")
MAX_EXPORT_BYTES = 2 * 1024 * 1024        # the export's files together, as UTF-8
MAX_BEFORE_BYTES = 512 * 1024             # the before-result: one metric,value row per count
MAX_REPORT_BYTES = 512 * 1024             # MIGREP1: the report argument (date, decisions, compare and build answers)
REPORT_KEYS = ("date", "decisions", "compare", "build")
SOURCES = ("snowflake", "databricks")
NOT_PROVEN = ("counts and totals, not values: equal numbers do not prove that every value is equal (a row can change "
              "and another change back)")
DECLARED = "declared, not counted"
# The instructions' sentence while the switch is on (server.py adds it); off, the instructions are as before.
SENTENCE = ("migration_plan reads a Snowflake or Databricks schema export given in the call and plans its move to "
            "Fabric (dry run; the declared keys and links are candidates, declared and not counted); "
            "migration_compare counts the landed tables in Fabric and compares them with the source's before-counts "
            "(counts and totals only; equal counts do not prove equal values).")


def on(environ=None) -> bool:
    """KRUSGRAPH_MIGRATION_TOOLS: registers migration_plan and migration_compare on the hosted server. Off by default."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def _bad(msg: str):
    from .infer import PlanInputError
    return PlanInputError(msg)


def _size(value) -> int:
    if isinstance(value, str):
        return len(value.encode("utf-8"))
    return len(json.dumps(value, default=str).encode("utf-8"))


def check_source(source_system) -> str:
    s = str(source_system or "").strip().lower()
    if s not in SOURCES:
        from .migrate import dbexport                           # DBEXP1 (KRUSGRAPH_DB_EXPORT): a database's export too
        if dbexport.on():
            if s in dbexport.ENGINES:
                return s
            raise _bad(f"source_system: snowflake, databricks, sqlserver or postgres, not {source_system!r}")
        raise _bad(f"source_system: snowflake or databricks, not {source_system!r}")
    return s


def check_export(export) -> dict:
    """The export as {kind: rows or text}, checked for shape and size; never read past the limit."""
    if isinstance(export, str):
        if _size(export) > MAX_EXPORT_BYTES:
            raise _bad(f"export: over {MAX_EXPORT_BYTES} bytes; export one schema, or fewer columns per file")
        try:
            export = json.loads(export)
        except (ValueError, RecursionError):
            raise _bad("export: give {file name: CSV text}, for example {\"tables.csv\": \"...\", \"columns.csv\": \"...\"}") from None
    if not isinstance(export, dict) or not export:
        raise _bad("export: give {file name: CSV text}, for example {\"tables.csv\": \"...\", \"columns.csv\": \"...\"}; "
                   "docs/MIGRATE-DATABRICKS-SNOWFLAKE.md section 2 has the queries")
    if _size(export) > MAX_EXPORT_BYTES:
        raise _bad(f"export: over {MAX_EXPORT_BYTES} bytes; export one schema, or fewer columns per file")
    return export


def check_before(before) -> dict:
    """The before-result as {metric: value}: CSV text (metric,value), JSON text, or the object itself."""
    from .migrate import compare as _cmp
    if before is None or before == "" or before == {}:
        raise _bad("before: give the result of the source's counting query (migration_plan's source_sql) as CSV text "
                   "with the columns metric,value")
    if isinstance(before, str) and "krusgraph-count-" in before[:4096]:   # DBPATH1's result has no totals to compare
        raise _bad("before: this is the counting result from before the move; the comparison also needs the totals. Run "
                   "migration_plan's source_sql and give its result (columns metric,value)")
    if _size(before) > MAX_BEFORE_BYTES:
        raise _bad(f"before: over {MAX_BEFORE_BYTES} bytes; it holds one metric,value row per count")
    if isinstance(before, dict):
        return {str(k): None if v is None else str(v) for k, v in before.items()}
    if not isinstance(before, str):
        raise _bad("before: CSV text with the columns metric,value")
    try:
        out = _cmp.parse_results(before)
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError, csv.Error):
        raise _bad("before: not read; it needs the columns metric and value, one row per count") from None
    if not out:
        raise _bad("before: no rows; it needs the columns metric and value, one row per count")
    return out


def _semantic(export) -> tuple[object, dict]:
    """MIGSEM1: with KRUSGRAPH_MIGRATION_SEMANTIC on, a semantic-layer file in the export (a .yaml or .yml file, or YAML
    that starts as one) is taken out of it and read on its own; off, the export is as given and nothing is added."""
    from .migrate import semantic
    if not semantic.on():
        return export, {}
    try:
        rest, files = semantic.split(export)
    except RecursionError:
        raise _bad("export: a semantic-layer file whose lists are nested too deeply") from None
    return rest, ({"semantic_files": files} if files else {})


COUNT_ROOM = 58_000                       # characters an answer may have with the counting script in it (server.MAX_RESULT_CHARS)
# What detail="full" leaves out, in this order, until the counting script fits: each is in the summary answer.
MAKE_ROOM = (("count_before_move", "keys"), ("count_before_move", "links"), ("count_before_move", "tables"), ("declared_status",),
             ("source_status",), ("views",), ("after_landing",), ("objects",), ("docs",), ("candidates",))


def _counts(export, source_system: str) -> tuple[object, dict]:
    """DBPATH1: for a database export, the counting script's result is taken out of the export and read on its own."""
    if source_system in SOURCES:
        return export, {}
    from .migrate import dbcount
    rest, text = dbcount.split(export)
    if text is not None and _size(text) > MAX_BEFORE_BYTES:
        raise _bad(f"export: the counting result is over {MAX_BEFORE_BYTES} bytes; it holds one short line per part")
    return rest, ({"counts": text} if text is not None else {})


def _with_count(answer: dict, count: dict, full: bool) -> None:
    """DBPATH1: count_before_move in migration_plan's answer, the candidates' status by it, and the step before landing."""
    label = {"holds": "declared, counted in the source: holds", "broken": "declared, counted in the source: broken"}
    if count["result"] != "none":
        keys = {(e["table"].lower(), tuple(c.lower() for c in e["columns"])): e for e in count["keys"]}
        links = {(e["source"].lower(), tuple(c.lower() for c in e["source_cols"]), e["target"].lower()): e for e in count["links"]}
        for e in answer["candidates"]["keys"]:
            hit = keys.get((e["table"].lower(), tuple(c.lower() for c in e["columns"])))
            e["status"] = label.get((hit or {}).get("status"), e["status"])
        for e in answer["candidates"]["links"]:
            hit = links.get((e["source"].lower(), tuple(c.lower() for c in e["source_cols"]), e["target"].lower()))
            e["status"] = label.get((hit or {}).get("status"), e["status"])
        answer["candidates"]["status"] = "each says its own: declared and not counted, or counted in the source"
    answer["count_before_move"] = count
    answer["next_steps"][0] = (
        "Before the move, count in the source: a database administrator reads count_before_move.script, runs the parts they "
        "allow, and gives the result with the export as krusgraph-counts.txt. It reads the tables; it is optional. "
        + answer["next_steps"][0])
    s, size = count["script"], lambda: len(json.dumps(answer, indent=2, default=str))
    if size() <= COUNT_ROOM or s["sql"] is None:
        return
    short = {**{k: v for k, v in s.items() if k not in ("sql", "parts", "apart")}, "sql": None, "parts": len(s["parts"]),
             "apart": [{k: v for k, v in x.items() if k != "sql"} for x in s["apart"][:20]]}
    if full and count["result"] == "none":                      # asked for in full, and nothing counted yet: the script first
        kept, gone = dict(answer), []
        answer["count_before_move"] = count = dict(count)
        for path in MAKE_ROOM:
            box = answer if len(path) == 1 else count
            if box.pop(path[-1], None) is not None:
                gone.append(".".join(path))
            if size() <= COUNT_ROOM - 1_000:
                answer["left_out"] = "to make room for the counting script; in the answer with detail=\"summary\": " + ", ".join(gone)
                return
        answer.clear()
        answer.update(kept)
        count = answer["count_before_move"]
        short["why_no_sql"] = ("the script does not fit an answer: export one schema or fewer tables, or write it with "
                               "fabric-backend migrate --count-sql")
    else:
        short["why_no_sql"] = ("the script does not fit this answer: detail=\"full\" returns it and leaves other parts out, and "
                               "fabric-backend migrate --count-sql writes it to a file")
    count["script"] = short


def _plan(export: dict, source_system: str, source_schema, **kw) -> dict:
    """migrate.plan_migration on the given files; what the reader refuses becomes bad_input with its reason."""
    from . import migrate
    try:
        return migrate.plan_migration(export, source_system, source_schema or None, **kw)
    except RecursionError:
        raise _bad("export: its lists or objects are nested too deeply; give each file as CSV text or a flat list of rows") from None
    except (ValueError, KeyError, TypeError, csv.Error) as e:
        if type(e).__name__ == "PlanInputError":
            raise
        raise _bad(f"export: {e}") from None


def _candidates(report: dict) -> dict:
    m = report["model"]
    return {"status": DECLARED, "rule": m["rule"], "provenance": m["provenance"],
            "why": "a declared key or link is what the source's metadata says, not what its rows hold; validate_plan and "
                   "migration_compare count each on the landed rows",
            "keys": [{"table": t, **key, "status": DECLARED} for t, key in m["keys"].items()],
            "links": [{**x, "status": DECLARED} for x in m["links"]],
            "not_applied": m["not_applied"]}


def summary_views(views: list[dict]) -> list[dict]:
    """Each view's translation in short, as the local plan_migration's summary gives it."""
    return [{k: v[k] for k in ("view", "status", "why")} | {"constructs": [f"{c['construct']} (line {c['line']}): {c['status']}"
                                                                         for c in v["constructs"]]} for v in views]


def check_report(report) -> dict:
    """MIGREP1: migration_plan's `report` argument, {} or {date, decisions, compare, build}, checked for shape and size."""
    if isinstance(report, str):
        try:
            report = json.loads(report) if report.strip() else {}
        except (ValueError, RecursionError):
            raise _bad("report: give an object, {} or {\"date\": \"YYYY-MM-DD\", \"decisions\": [...], \"compare\": {...}, \"build\": {...}}") from None
    if report is True:
        report = {}
    if not isinstance(report, dict):
        raise _bad("report: give an object, {} or {\"date\": \"YYYY-MM-DD\", \"decisions\": [...], \"compare\": {...}, \"build\": {...}}")
    if _size(report) > MAX_REPORT_BYTES:
        raise _bad(f"report: over {MAX_REPORT_BYTES} bytes; pass migration_compare's and verify_build's answers in summary detail")
    unknown = sorted(set(report) - set(REPORT_KEYS))
    if unknown:
        raise _bad(f"report: unknown field(s) {', '.join(unknown)}; the fields are {', '.join(REPORT_KEYS)}")
    if report.get("decisions") is not None and not isinstance(report["decisions"], list):
        raise _bad("report.decisions: a list of {item, review, reason}, the ids review_plan uses")
    return report


def report_answer(out: dict, export, report: dict) -> dict:
    """MIGREP1: the migration report (migrate/report.py) instead of the plan: the JSON file and the Markdown next to it."""
    from .migrate import report as _rep
    try:
        rep = _rep.build(out, export, date=report.get("date"), decided=report.get("decisions"),
                         compare=report.get("compare"), build_answer=report.get("build"))
    except _rep.ReportInputError as e:
        raise _bad(str(e)) from None
    return _rep.answer(rep)


def plan_answer(export, source_system, source_schema=None, target: str = "lakehouse", detail: str = "summary",
                report=None) -> dict:
    """migration_plan's answer: the plan of migrate.plan_migration, with the candidates and the next steps. MIGREP1:
    with `report` ({} or its fields) the answer is the migration report instead; None, the answer is as before."""
    from .evidence import pick_detail
    source_system = check_source(source_system)
    export = check_export(export)
    if str(target or "lakehouse").lower() not in ("lakehouse", "warehouse"):
        raise _bad("target: lakehouse or warehouse")
    if report is not None:
        report = check_report(report)
    from .migrate import declared
    export, counts = _counts(export, source_system)
    export, kw = _semantic(export)
    kw.update(counts)
    out = _plan(export, source_system, source_schema, target=target or "lakehouse", not_landed=declared.HOSTED_NOT_LANDED, **kw)
    if report is not None:
        return report_answer(out, export, report)
    r = out["report"]
    full = pick_detail(detail) == "full"
    objects = [{k: v for k, v in o.items() if k in ("object", "kind", "flags", "target", "landing", "columns", "column_findings", "sql")}
               for o in r["objects"]]
    tables = [o["object"] for o in r["objects"] if o["kind"] != "view"]
    answer = {
        "dry_run": True, "source": r["source"], "schema": r["schema"], "target": r["prefer"],
        "summary": (f"{r['counts']['tables']} tables and {r['counts']['views']} views in {r['source']} schema {r['schema']}; "
                    f"{len(r['model']['keys'])} declared keys and {len(r['model']['links'])} declared links as candidates "
                    f"({DECLARED}); {len(r['manual'])} things a person does by hand. Nothing was created."),
        "tables": tables, "counts": r["counts"], "landing_counts": r["landing_counts"], "sql_counts": r["sql_counts"],
        "objects": objects,
        "candidates": _candidates(r),
        "not_carried": r["manual"],
        "views": r["views"] if full else summary_views(r["views"]),
        "after_landing": {"source_sql": r["after_landing"]["source_sql"], "how": (
            "Run source_sql in " + r["source"] + " and save its result (columns metric,value) as CSV; that is migration_compare's before.")}
        | ({"fabric_sql": r["after_landing"]["fabric_sql"]} if full else {}),
        "next_steps": [
            "Land the tables in Fabric (mirroring or a Copy job, as each object's landing says); a person sets that up, "
            "Krusgraph creates nothing here.",
            f"Run after_landing.source_sql in {r['source']} and save the result as CSV (metric,value).",
            "Call migration_compare with the same export, that CSV as before, and the workspace, source and schema the "
            "tables landed in: it counts the same on the Fabric side and lists the differences.",
            "Call validate_plan on the landed schema to count each declared key and link on the rows.",
        ],
        "not_done": r["not_done"], "ignored": r["ignored"],
        "docs": r["docs"] if full else sorted(r["docs"]),
        "note": NOT_PROVEN,
    }
    if "declared_status" in r:                                  # MIGKEYS1 (KRUSGRAPH_MIGRATION_KEYS): nothing counted here
        answer["declared_status"] = r["declared_status"]
    if "semantic_layer" in r:                                   # MIGSEM1 (KRUSGRAPH_MIGRATION_SEMANTIC)
        answer["semantic_layer"] = r["semantic_layer"]
    if "source_status" in r:                                    # DBEXP1 (KRUSGRAPH_DB_EXPORT): what the engine says
        answer["source_status"] = r["source_status"]
    if "count_before_move" in r:                                # DBPATH1 (KRUSGRAPH_DB_EXPORT): counted in the source
        _with_count(answer, r["count_before_move"], full)
    return answer


def check_by(by):
    """OSSMIG2 (KRUSGRAPH_MIGRATION_METRICS): migration_compare's `by`, or None; ignored with the switch off. The chosen
    column's values stand in the answer, so the no-row-values mode refuses it."""
    from . import switches
    from .migrate import metrics
    if not metrics.on() or not str(by or "").strip():
        return None
    if switches.no_row_values():
        raise _bad(f"by: the values of the column would stand in the answer, and this server runs with {switches.NO_ROW_VALUES}; leave by out to compare the totals")
    return str(by).strip()


def compare_answer(export, source_system, before, fabric_schema, fabric_execute, source_schema=None,
                   detail: str = "summary", by: str | None = None) -> dict:
    """migration_compare's answer from a connected Fabric schema: plan_migration with before and the Fabric side counted.
    The caller has checked export and before (check_export, check_before) before it opened the connection."""
    from .evidence import pick_detail
    export = _counts(export, source_system)[0]      # the comparison needs the totals too: `before`, not the counting result
    export, kw = _semantic(export)
    out = _plan(export, source_system, source_schema, fabric_schema=fabric_schema, before=before,
                fabric_execute=fabric_execute, fabric_schema_name=fabric_schema.schema,
                fabric_item=getattr(fabric_execute, "source_item", None), **kw, **({"by": by} if by else {}))
    r = out["report"]
    full = pick_detail(detail) == "full"
    cmp = r.get("comparison")
    answer = {"source": r["source"], "schema": r["schema"], "fabric_schema": fabric_schema.schema}
    if cmp is None:
        answer.update({
            "error": f"none of the export's tables was found in the Fabric schema {fabric_schema.schema!r}, so nothing was counted there",
            "kind": "table_not_found",
            "hint": "Name the schema the tables landed in (list_tables shows a source's tables), or land them first.",
        })
        return answer
    answer.update({
        "verdict": cmp["verdict"], "kept": cmp["kept"], "differences": cmp["differences"],
        "tables": cmp["tables"], "links": cmp["links"],
        "not_on_fabric_side": r["after_landing"]["not_on_fabric_side"],
        "fabric_checks": r.get("fabric_checks"),
        "candidates": {"status": DECLARED, "rule": r["model"]["rule"],
                       "keys": len(r["model"]["keys"]), "links": len(r["model"]["links"]),
                       "counted": "fabric_checks counts each declared key and link on the landed rows (validate_plan's checks)"},
        "note": NOT_PROVEN,
        "values": "no row value was read into this answer: only counts and sums, on both sides",
    })
    if "declared_status" in r:                                  # MIGKEYS1 (KRUSGRAPH_MIGRATION_KEYS): declared, then counted
        answer["declared_status"] = r["declared_status"]
    if "semantic_layer" in r:                                   # MIGSEM1 (KRUSGRAPH_MIGRATION_SEMANTIC): the same count
        answer["semantic_layer"] = r["semantic_layer"]
    if full:
        answer["report_markdown"] = r.get("report_markdown")
        answer["fabric_sql"] = r["after_landing"]["fabric_sql"]
    if "semantic_layer" in answer:                              # OSSMIG1: the model draft's files, when asked for and they fit
        from .migrate import to_model
        answer["semantic_layer"] = to_model.short(
            r["semantic_layer"], full, lambda sl: len(json.dumps({**answer, "semantic_layer": sl}, indent=2, default=str)) <= COUNT_ROOM)
        sl = answer["semantic_layer"]
        if "reconcile" in sl:
            from .migrate import reconcile
            sl["reconcile"] = reconcile.fit(sl["reconcile"], lambda x: len(json.dumps(
                {**answer, "semantic_layer": {**sl, "reconcile": x}}, indent=2, default=str)) <= COUNT_ROOM)
        if "by" in (r["semantic_layer"].get("reconcile") or {}):   # OSSMIG2: said where it is no longer only counts and sums
            answer["values"] = (f"counts and sums on both sides, and the different values of {r['semantic_layer']['reconcile']['by']}, the column you "
                                "chose to split the metrics by; no other row value was read into this answer")
    return answer
