"""Snowflake or Azure Databricks to Microsoft Fabric: a checked model and a migration plan, not just copied tables
(round MG1). docs/MIGRATE-DATABRICKS-SNOWFLAKE.md.

    metadata.read(folder, "snowflake"|"databricks")  the customer's exports of INFORMATION_SCHEMA / SHOW ... KEYS
    plan.build(model, prefer="lakehouse")            per object: Fabric target, how it lands (Microsoft's pages, dated),
                                                     column types that do not carry, view SQL against Fabric T-SQL;
                                                     the declared keys and links as candidates in a Krusgraph plan
    compare.counting_sql(...) / compare.compare(...) after landing: rows, key uniqueness, orphans and totals per table,
                                                     before and after
    plan_migration(...)                              all of it in one call (the CLI command and the local MCP tool)

Deterministic: fixed rules and counts, no model, no network. Reads local files; on the Fabric side it runs one
read-only counting query when it is given a connection. Creates nothing anywhere (dry run only). Tested on synthetic
exports written for the tests (tests/fixtures/mg1/), not on an export from a customer's account. Snowflake,
Databricks and Fabric are named only to say what is read and what is planned; Krusgraph is not affiliated with them.
"""
from __future__ import annotations

from . import compare, declared, metadata, metrics, plan, reconcile, semantic, sqlrules, to_model

__all__ = ["compare", "declared", "metadata", "metrics", "plan", "reconcile", "semantic", "sqlrules", "to_model", "plan_migration"]


def _read(export, source, schema):
    """DBEXP1: a SQL Server or PostgreSQL export (KRUSGRAPH_DB_EXPORT on) through dbexport.read; else MG1's reader."""
    if str(source).lower() in ("snowflake", "databricks"):
        return metadata.read(export, source, schema), None
    from . import dbexport
    if dbexport.on() and str(source).lower() in dbexport.ENGINES:
        return dbexport.read(export, source, schema), dbexport
    return metadata.read(export, source, schema), None


def plan_migration(export, source: str, schema: str | None = None, target: str = "lakehouse", fabric_schema=None,
                   before=None, after=None, fabric_execute=None, fabric_schema_name: str | None = None,
                   keys=None, confirmed=None, fabric_dialect: str = "tsql", not_landed: str | None = None,
                   semantic_files: list | None = None, counts=None, count_options: dict | None = None,
                   fabric_item: dict | None = None, by: str | None = None) -> dict:
    """The whole answer as a dict.

    export          the folder (or JSON file) of the source's metadata exports
    fabric_schema   a Schema of the landed tables (their INFORMATION_SCHEMA.COLUMNS); None: plan on the source's names
    before / after  {metric: value} from the counting queries (compare.read_results of the saved CSVs)
    fabric_execute  a read-only connection to the Fabric side: runs validate_plan's checks and the 'after' query
    not_landed      MIGKEYS1: the reason a declared key is not counted when there is no Fabric side (the caller's words)
    semantic_files  MIGSEM1 (KRUSGRAPH_MIGRATION_SEMANTIC): the semantic-layer files split from the export
                    (semantic.split); None: split here when the switch is on. The callers split only with the switch on
    counts          DBPATH1 (KRUSGRAPH_DB_EXPORT): the result of the counting script (dbcount.read: a str is its text, a Path its file), run
                    in the source before the move; None: taken from `export` when it holds that file too
    count_options   DBPATH1: dbcount.script's skip, max_rows and skip_enforced
    fabric_item     OSSMIG1: the landed item (name, type, SQL endpoint), for the semantic model draft's connection
    by              OSSMIG2 (KRUSGRAPH_MIGRATION_METRICS): "table.column", also compare each metric per value of it
    """
    from .. import evidence
    readings = fd = None
    if semantic.on() or semantic_files is not None:      # MIGSEM1: the semantic layer's keys and links (off by default)
        if semantic_files is None:
            export, semantic_files = semantic.split(export)
        readings = semantic.read_all(semantic_files) if semantic_files else None
    if str(source).lower() not in metadata.SOURCES:      # DBPATH1: the counting result can come with the export
        from . import dbcount
        export, given = dbcount.split(export)
        counts = given if counts is None else counts
    m, eng = _read(export, source, schema)
    if readings is not None:             # OSSMIG1: a manifest read above is not also "ignored" by the metadata reader (a folder)
        stems = {f"file {f['name'].lower().removesuffix('.json')}" for f in semantic_files}
        m.ignored = [x for x in m.ignored if x["what"].lower() not in stems]
    k_in, c_in = keys, confirmed
    if readings is not None:
        fd = semantic.feed(readings, m, fabric_schema if fabric_schema is not None else plan.to_schema(m), keys, confirmed)
        k_in, c_in = semantic.arguments(fd, keys, confirmed)
    p, report = plan.build(m, target, fabric_schema, k_in, c_in)
    if fd is not None:
        semantic.relabel(p, fd)
        report["plan_summary"] = p.summary()
    # what should arrive: the plan on the source's own names; each side's query in its own spelling
    if fabric_schema is None:
        p_src = p
    elif fd is None:
        p_src = plan.model(m, None, keys, confirmed)[0]
    else:
        fd_src = semantic.feed(readings, m, plan.to_schema(m), keys, confirmed)
        p_src = plan.model(m, None, *semantic.arguments(fd_src, keys, confirmed))[0]
        semantic.relabel(p_src, fd_src)
    sp = compare.spec(p_src, m)
    src_names, fab_names = {}, {}
    find = plan.finder(p.schema)
    for t in m.tables.values():
        src_names[t.name.lower()] = t.name
        for c in t.columns:
            src_names[f"{t.name.lower()}.{c.name.lower()}"] = c.name
        ft = find(t.name) if t.kind != "view" else None
        if ft is not None:
            fab_names[t.name.lower()] = ft.name
            by_norm = {metadata.norm(c): c for c in ft.column_names}
            for c in t.columns:
                if metadata.norm(c.name) in by_norm:
                    fab_names[f"{t.name.lower()}.{c.name.lower()}"] = by_norm[metadata.norm(c.name)]
    sp_fab = compare.present(sp, fab_names)
    fab_schema_name = fabric_schema_name or p.schema.schema
    report["after_landing"] = {
        "source_sql": compare.counting_sql(sp, m.source, m.schema, src_names),
        "fabric_sql": compare.counting_sql(sp_fab, "tsql", fab_schema_name, fab_names),
        "not_on_fabric_side": sorted(set(sp["tables"]) - set(sp_fab["tables"])),
        "how": "run source_sql in the source and save the result (metric,value) as CSV; run fabric_sql on the Fabric SQL analytics "
               "endpoint or Warehouse after landing (or let the local server run it); then compare",
    }
    v = None
    if fabric_execute is not None:
        v = evidence.validate(p, fabric_execute, max_items=200)
        report["fabric_checks"] = {"summary": v.get("summary"),
                                   "keys": [{"table": k["table"], "verdict": k.get("verdict")} for k in v.get("keys", [])],
                                   "links": [{"source": r["source"], "target": r["target"], "orphans": r.get("orphans")}
                                             for r in v.get("relationships", [])],
                                   "header_amounts": [{"header": f["header"], "line": f["line"], "columns": list(f["amount_columns"])}
                                                      for f in (v.get("amount_levels") or {}).get("findings", [])]}
        if after is None and sp_fab["tables"]:
            after = compare.run(fabric_execute, compare.counting_sql(sp_fab, fabric_dialect, fab_schema_name, fab_names))
    if before is not None and after is not None:
        cmp = compare.compare(before, after, sp)
        report["comparison"] = cmp
        report["report_markdown"] = compare.markdown(cmp, metadata.LABEL[m.source], report.get("fabric_checks"))
    count = None
    if eng is not None:                  # DBPATH1: count in the source before the move, by a script the customer runs
        count = dbcount.status(m, p_src, counts)
        count["script"] = dbcount.script(m, p_src, **(count_options or {}))
        if before is None:
            before = dbcount.as_before(count) or None
    if declared.on() or eng is not None:  # MIGKEYS1: declared, then counted (KRUSGRAPH_MIGRATION_KEYS, off by default)
        report["declared_status"] = declared.status(
            m, p, report["model"], v, sp=sp, before=before, landed=fabric_schema is not None,
            not_landed=not_landed or declared.NOT_LANDED, item_kind="Warehouse" if report["prefer"] == "warehouse" else "Lakehouse")
    if eng is not None:                  # DBEXP1: what the engine says of each constraint, and its own row estimates
        eng.restate(report, p, m)
        report["source_status"] = eng.source_status(m)
        report["count_before_move"] = count
        report["manual"] = report["manual"] + count["broken"]
    if readings is not None:             # MIGSEM1: counted by the same validate_plan call, in MIGKEYS1's words
        report["semantic_layer"] = semantic.status(readings, fd, v, not_landed or declared.NOT_LANDED)
        if v is not None:                # OSSMIG1: what was counted and holds, and the metrics DAX has, as a model draft
            rich = {"execute": fabric_execute, "dialect": fabric_dialect, "platform": m.source} if metrics.on() else None   # OSSMIG2
            report["semantic_layer"]["model"] = to_model.build(readings, report["semantic_layer"], fd["datasets"], p, v, fabric_item, rich)
            if rich is not None:
                report["semantic_layer"]["reconcile"] = reconcile.build(
                    rich.get("good") or [], p.schema, {"dialect": m.source, "schema": m.schema, "names": src_names, "landed": fab_names},
                    {"execute": fabric_execute, "dialect": fabric_dialect, "schema": fab_schema_name}, before, by)
    return {"plan": p, "report": report, "spec": sp}
