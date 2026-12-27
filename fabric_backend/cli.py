"""fabric-backend CLI.

  fabric-backend plan   columns.csv [--keys keys.csv] [--mermaid out.mmd] [--json plan.json]
  fabric-backend definition columns.csv --name MyApi --workspace WS --source-item ID [--source-type ...] --out def.json
  fabric-backend deploy def.json --workspace WS
  fabric-backend rayfin columns.csv|metadata.json [--keys keys.csv] --connector sales [--source-type SqlAnalyticsEndpoint] [--page-table T] [--out .]
  fabric-backend create --workspace WS --source <lakehouse name|id> --name MyApi --odbc "<connection string>"
  fabric-backend semantic-model columns.csv --name MyModel --sql-endpoint <host> --source-name <lakehouse> [--source-kind Lakehouse] [--schemas-enabled] [--out .]
  fabric-backend join-path columns.csv START END [--keys keys.csv] [--schema dbo]
  fabric-backend dictionary columns.csv [--source-name X] [--out dictionary.md]
  fabric-backend dbt columns.csv [--source-name X] [--database X] [--out schema.yml]
  fabric-backend analyze columns.csv [--json analysis.json]
  fabric-backend views columns.csv [--views-schema krusgraph]
  fabric-backend csn model.json|folder [--columns columns.csv] [--schema dbo] [--prefix dsp_] [--json out.json]
  fabric-backend migrate EXPORT_DIR --source snowflake|databricks [--schema S] [--target lakehouse|warehouse] [--fabric-columns columns.csv]
                         [--counting-sql DIR] [--before source.csv --after fabric.csv] [--report report.md] [--json out.json]
  fabric-backend demo [--sample | --folder DIR | --odbc "<connection string>" | --columns columns.csv] [--schema dbo] [--port 8765] [--no-browser]

`plan` and `definition` work offline from an INFORMATION_SCHEMA.COLUMNS export (csv with
table_schema, table_name, column_name, data_type, ordinal_position). `create` needs a SQL
connection (pyodbc) to the SQL analytics endpoint / warehouse and a Fabric token (az login, or
notebookutils inside Fabric).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import create
from .deploy import deploy
from .graphql import definition
from .infer import plan
from .rayfin import rayfin_files, write_rayfin
from .schema import Schema


def _csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _keys_arg(path: str | None) -> dict[str, list[str]] | None:
    if not path:
        return None
    out: dict[str, list[str]] = {}
    for r in _csv(path):
        out.setdefault(r["table_name"], []).append(r["column_name"])
    return out


def cmd_plan(a) -> int:
    p = plan(_source(a), _keys_arg(a.keys))
    print(p.summary())
    for r in p.relationships:
        print(f"  {r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}  [{r.rule}]")
    for x in p.ambiguous:
        print(f"  ? {x['table']}.{x['column']} could point at {x['candidates']} — add to confirmed")
    if a.mermaid:
        Path(a.mermaid).write_text(p.mermaid(), encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps({
            "keys": {t: k for t, (k, _) in p.keys.items()},
            "relationships": [r.__dict__ for r in p.relationships], "ambiguous": p.ambiguous}, indent=2), encoding="utf-8")
    return 0


def cmd_definition(a) -> int:
    p = plan(_source(a), _keys_arg(a.keys))
    env = definition(p, a.name, a.workspace, a.source_item, a.source_type, writable=a.writable)
    Path(a.out).write_text(json.dumps(env, indent=2), encoding="utf-8")
    n = len(p.schema)
    print(f"wrote {a.out}: {n} types, {len(p.relationships)} relationships; skipped: {env.get('skipped_relationships', [])}")
    return 0


def cmd_deploy(a) -> int:
    env = json.loads(Path(a.definition).read_text(encoding="utf-8"))
    print(json.dumps(deploy(env, a.workspace), indent=2))
    return 0


def cmd_rayfin(a) -> int:
    p = plan(_source(a), _keys_arg(a.keys))
    files = rayfin_files(p, a.connector, a.source_type, relationships=not a.no_relationships, page_table=a.page_table)
    written = write_rayfin(files, a.out)
    for path in written:
        print("wrote", path)
    for rel in sorted(set(files) - {x.relative_to(a.out).as_posix() for x in written}):
        print("kept", Path(a.out) / rel, "(the project's own)")
    return 0


def cmd_ontology(a) -> int:
    from .ontology import ontology_files
    p = plan(_source(a), _keys_arg(a.keys))
    files = ontology_files(p, a.name, workspace_id=a.workspace, item_id=a.source_item, item_name=a.source_name or a.source_item,
                           item_kind=a.source_kind, schema=a.schema, sql_endpoint=a.sql_endpoint or "")
    for path in write_rayfin(files, a.out):                        # same writer: {relative path: text} under --out
        print("wrote", path)
    return 0


def _source(a) -> Schema:
    """The columns file: an INFORMATION_SCHEMA.COLUMNS export (CSV) or the metadata.json that `npx rayfin connector add`
    writes. With metadata.json and no --schema the file's first schema is used, and every command labels its output with
    the schema actually read."""
    if a.columns.endswith(".json"):
        src = Schema.from_rayfin_metadata(a.columns, None if a.schema == "dbo" else a.schema)
    else:
        src = Schema.from_information_schema(_csv(a.columns), schema=a.schema)
    a.schema = src.schema
    return src


def cmd_semantic_model(a) -> int:
    from .semantic_model import draft
    p = plan(_source(a), _keys_arg(a.keys))
    info = dict(workspace_id="", item_id="", item_name=a.source_name, item_kind=a.source_kind, schema=a.schema,
                sql_endpoint=a.sql_endpoint, sql_db=a.database or a.source_name,
                schemas_enabled=True if a.source_kind != "Lakehouse" else (True if a.schemas_enabled else None))
    out = draft(p, info, a.name)
    for path in write_rayfin(out["parts"], Path(a.out) / f"{a.name}.SemanticModel"):
        print("wrote", path)
    s = out["summary"]
    print(f"{s['tables']} tables, {s['relationships_active']} active and {s['relationships_inactive']} inactive relationships; see README.generated.md")
    return 0


def cmd_join_path(a) -> int:
    from .paths import join_path
    out = join_path(plan(_source(a), _keys_arg(a.keys)), a.start, a.end)
    if not out["paths"]:
        print(out["note"])
        for s in out.get("suggestions", []):
            print(f"  suggestion: confirmed={json.dumps(s['confirmed'])}  ({s['why']})")
        return 1
    for i, path in enumerate(out["paths"], 1):
        print(f"path {i}: " + " -> ".join(path["tables"]) + f"  ({path['hops']} hops, cost {path['cost']})")
        for st in path["steps"]:
            print(f"  {st['from']} -> {st['to']}  on {', '.join(st['on'])}  [{st['rule']} {st['certainty']}] {st['direction']}")
        print(path["sql"])
    if out.get("safest"):
        print("safest: " + " -> ".join(out["safest"]["tables"]) + f"  (cost {out['safest']['cost']}): {out['safest']['why']}")
    return 0


def cmd_dictionary(a) -> int:
    from .dictionary import data_dictionary
    md = data_dictionary(plan(_source(a), _keys_arg(a.keys)), a.source_name or Path(a.columns).stem, a.schema)
    Path(a.out).write_text(md, encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


def cmd_dbt(a) -> int:
    from .dbt import schema_yml
    yml = schema_yml(plan(_source(a), _keys_arg(a.keys)), a.source_name or a.schema, a.schema, database=a.database, arguments_block=not a.legacy_arguments)
    Path(a.out).write_text(yml, encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


def cmd_sap_verify(a) -> int:
    """A saved validate_plan answer on SAP tables -> a proposal per pack relationship; --write records the verified ones."""
    from . import sap_pack
    validation = json.loads(Path(a.validation).read_text(encoding="utf-8"))
    if isinstance(validation, dict) and validation.get("detail") == "summary":       # n101: the summary leaves passing checks out
        print('error: this is validate_plan\'s summary, which lists passing checks only as a count; run validate_plan with '
              'detail="full" and save that answer.', file=sys.stderr)
        return 2
    report = sap_pack.verification(validation, a.where, a.when)
    print(sap_pack.verification_markdown(report))
    if a.write:
        for line in sap_pack.write_verified(report):
            print("verified:", line)
    return 0


def cmd_csn(a) -> int:
    """CDS2: what a CSN file (or a folder of them) declares; with --columns, the plan with the CSN's keys and links
    first (rule "CSN metadata"), and what did not match the tables. Reads local files only."""
    from . import csn
    model = csn.read(a.csn)
    if not a.columns:
        out = csn.summary(model)
        for n, e in out["entities"].items():
            print(f"{n} ({e['kind']}{', ' + e['data_category'] if e.get('data_category') else ''}): key {', '.join(e['keys']) or '-'}")
            for x in e["associations"]:
                print(f"  {x['name']} -> {x['target']} {x['cardinality']}: " + ("; ".join(x["on"]) if x["on"] else "not read: " + x.get("why", "")))
            for x in e.get("amounts", []):
                print(f"  amount {x['column']} in {x['currency']} ({x['from']})")
        for x in out["ignored"]:
            print(f"  ignored: {x['what']}: {x['why']}")
    else:
        p, out = csn.plan(_source(a), model, prefix=a.prefix)
        print(p.summary())
        for t, (k, r) in p.keys.items():
            print(f"  key {t}({', '.join(k)})  [{r}]")
        for r in p.relationships:
            print(f"  {r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}  [{r.rule}]")
        for x in out["amounts"]:
            print(f"  {x['kind']} {x['table']}.{x['column']}: {x['level']} level")
        for x in out["not_applied"]:
            print(f"  not applied: {x['association']}: {x['why']}")
        for x in out["unmatched"]:
            print(f"  no table: {x['entity']}: {x['why']}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


def cmd_migrate(a) -> int:
    """MG1: Snowflake or Databricks metadata exports -> a migration plan for Fabric (target, landing, view SQL, declared
    keys and links as candidates); with --before/--after the before-and-after report. Reads local files only; creates nothing."""
    from . import migrate
    from .migrate import compare
    fab = Schema.from_information_schema(_csv(a.fabric_columns), schema=a.fabric_schema or a.schema or "dbo") if a.fabric_columns else None
    more = {}
    if getattr(a, "counts", None) or getattr(a, "count_sql", None):   # DBPATH1 (KRUSGRAPH_DB_EXPORT): count before the move
        if a.source not in _db_engines_of():
            print("fabric-backend: --counts and --count-sql are for --source sqlserver or postgres", file=sys.stderr)
            return 2
        more = {"counts": [Path(x) for x in a.counts] if a.counts else None, "count_options": {
            "skip": a.count_skip or [], "max_rows": a.count_max_rows or None, "skip_enforced": a.count_skip_enforced}}
    out = migrate.plan_migration(a.export, a.source, a.schema, a.target, fabric_schema=fab,
                                 before=compare.read_results(a.before) if a.before else None,
                                 after=compare.read_results(a.after) if a.after else None, **more)
    r = out["report"]
    print(f"{r['source']} schema {r['schema']}: {r['counts']['tables']} table(s), {r['counts']['views']} view(s); target preference {r['prefer']} (dry run)")
    print(out["plan"].summary())
    for o in r["objects"]:
        print(f"  {o['object']} ({o['kind']}): {o['target']}; {o['landing']['how']}" + (f"; SQL {o['sql']['status']}" if "sql" in o else ""))
        for c in o["column_findings"]:
            print(f"    column {c['column']} {c['type']}: {c['short']} does not land as a plain column")
    for t, k in r["model"]["keys"].items():
        print(f"  key {t}({', '.join(k['columns'])})  [{k['rule']}]")
    for x in r["model"]["links"]:
        print(f"  {x['source']}.{'+'.join(x['source_cols'])} -> {x['target']}.{'+'.join(x['target_cols'])}  [{x['rule']}]")
    for x in r["model"]["not_applied"]:
        print(f"  not applied: {x['object']}: {x['why']}")
    print("manual:")
    for x in r["manual"]:
        print(f"  - {x}")
    if a.counting_sql:
        d = Path(a.counting_sql); d.mkdir(parents=True, exist_ok=True)
        (d / f"before_{a.source}.sql").write_text(r["after_landing"]["source_sql"] + "\n", encoding="utf-8")
        (d / "after_fabric.sql").write_text(r["after_landing"]["fabric_sql"] + "\n", encoding="utf-8")
        print(f"wrote {d / f'before_{a.source}.sql'} and {d / 'after_fabric.sql'}")
    if "count_before_move" in r:
        _count_before_move(r["count_before_move"], a)
    if "comparison" in r:
        print(r["report_markdown"])
        if a.report:
            Path(a.report).write_text(r["report_markdown"], encoding="utf-8")
    elif bool(a.before) != bool(a.after):
        print("fabric-backend: --before and --after go together", file=sys.stderr)
        return 2
    if getattr(a, "migration_report", None):                      # MIGREP1 (KRUSGRAPH_MIGRATION_TOOLS=1)
        from .migrate import report as _rep
        read = lambda f: json.loads(Path(f).read_text(encoding="utf-8")) if f else None   # noqa: E731
        try:
            rep = _rep.build(out, a.export, date=a.date, decided=read(a.decisions), build_answer=read(a.build))
        except _rep.ReportInputError as e:
            print(f"fabric-backend: {e}", file=sys.stderr)
            return 2
        j, m = _rep.write(rep, a.migration_report)
        print(f"wrote {j} and {m}")
    if a.json:
        Path(a.json).write_text(json.dumps(r, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return 0


def _db_engines_of() -> tuple:
    from .migrate import dbexport
    return dbexport.ENGINES


def _count_before_move(c: dict, a) -> None:
    """DBPATH1: what the counting result says per key and link, and with --count-sql the scripts to run."""
    print("counted in the source before the move:" if c["result"] != "none" else "not counted in the source yet:")
    print(f"  {c['says']}")
    if c["result"] != "none":
        for e in c["keys"] + c["links"]:
            what = f"key {e['table']}({', '.join(e['columns'])})" if "table" in e else \
                f"{e['source']}.{'+'.join(e['source_cols'])} -> {e['target']}.{'+'.join(e['target_cols'])}"
            print(f"  {what}: {e['says']}")
    for x in c["findings"]:
        print(f"  note: {x}")
    if getattr(a, "count_sql", None):
        s, d = c["script"], Path(a.count_sql)
        if s["sql"] is None:
            print("  no script: the database's or the schema's name holds a character a script cannot carry")
            return
        d.mkdir(parents=True, exist_ok=True)
        (d / s["file"]).write_text(s["sql"], encoding="utf-8")
        print(f"wrote {d / s['file']}: {len(s['parts'])} part(s); it reads the tables, so let the database's administrator read it first")
        print(f"  run: {s['run']}")
        for x in s["apart"]:
            f = d / x["file"]
            f.write_text(x["sql"] + "\n", encoding="utf-8")
            print(f"wrote {f}: apart, because it {x['cost']}")
            print(f"  run: {x['run']}   then give both results: --counts FILE --counts FILE")
        for x in s["left_out"]:
            print(f"  left out: {x['of']}: {x['why']}")


def cmd_db_export_sql(a) -> int:
    """DBEXP1: the export script a database administrator reads and runs; Krusgraph runs nothing."""
    from .migrate import dbexport
    sys.stdout.write(dbexport.script(a.engine))
    return 0


def cmd_sap_demo(a) -> int:
    """Synthetic SAP-shaped tables as CSV files and the notebook that loads them into a lakehouse (run it yourself)."""
    from . import sap_demo
    if a.mode == "mirror":
        return _sap_demo_mirror(a)
    if a.mode == "iceberg":
        return _sap_demo_iceberg(a)
    if a.tilde_names or a.upload or a.landing_zone or a.write:
        print("fabric-backend: --tilde-names, --landing-zone, --upload and --write go with `sap-demo mirror` or `sap-demo iceberg`",
              file=sys.stderr)
        return 2
    a.prefix = sap_demo.PREFIX if a.prefix is None else a.prefix
    if a.notebook:
        Path(a.notebook).write_text(sap_demo.notebook_inline(a.prefix, full=a.full), encoding="utf-8")
        print("wrote", a.notebook, "- paste it into one notebook cell attached to the lakehouse and run it; nothing to upload.")
        return 0
    for path in sap_demo.write_csv(a.out, a.prefix, full=a.full):
        print("wrote", path)
    print("Upload the folder's files to the lakehouse under Files/sap_demo, open load_sap_demo.py as a notebook attached "
          "to that lakehouse, and run it. Every value is made up; see docs/LIVE-TEST-SAP.md, part 0.")
    return 0


def _sap_demo_mirror(a) -> int:
    """TB2: the demo tables in the open mirroring landing-zone format; upload only with --upload (fabric_backend/sap_landing.py)."""
    from . import sap_landing
    if a.write or a.workspace_id or a.lakehouse_id:
        print("fabric-backend: --write, --workspace-id and --lakehouse-id go with `sap-demo iceberg`; `sap-demo mirror` sends "
              "with --landing-zone and --upload", file=sys.stderr)
        return 2
    if a.upload and not a.landing_zone:
        print("fabric-backend: --upload needs --landing-zone (the URL on the mirrored database's Home page)", file=sys.stderr)
        return 2
    try:
        kw = dict(prefix=a.prefix or "", tilde=a.tilde_names, fmt=a.format, changes=not a.no_changes, full=a.full,
                  schema_folder=a.schema_folder)
        if not a.landing_zone:                                  # local files only; sending builds the same files in memory
            out = a.out if a.out != "sap_demo" else "sap_demo_landing"
            written = sap_landing.write(out, **kw)
            for path in written:
                print("wrote", path)
            print(f"The folder mirrors Files/LandingZone ({len(written)} files). To send the same files: --landing-zone <URL> "
                  "for a dry run, then the same with --upload. Every value is made up; see docs/LIVE-TEST-SAP.md, part 0c.")
            return 0
        files = sap_landing.landing_files(**kw)
        r = sap_landing.upload(files, a.landing_zone, upload=a.upload)
    except (ValueError, RuntimeError, FileExistsError) as e:
        print(f"fabric-backend: {e}", file=sys.stderr)
        return 2
    for line in r["calls"]:
        print(("would send " if r["dry_run"] else "") + line)
    if r["dry_run"]:
        print(r["next"])
        return 0
    if r.get("stopped_at"):
        print(f"stopped after {r['sent']} calls at {r['stopped_at']}: {r['why']}. Nothing was deleted or overwritten.", file=sys.stderr)
        return 1
    print(f"sent {r['sent']} calls for {r['files']} files. Wait for the mirrored database to show the rows replicated.")
    return 0


def _sap_demo_iceberg(a) -> int:
    """TB2: the demo tables as native Iceberg tables through OneLake's Iceberg REST catalog; only with --write."""
    from . import sap_iceberg
    if a.upload or a.landing_zone or a.no_changes or a.schema_folder or a.format != "csv":
        print("fabric-backend: --landing-zone, --upload, --format, --no-changes and --schema-folder go with `sap-demo mirror`",
              file=sys.stderr)
        return 2
    if not (a.workspace_id and a.lakehouse_id):
        print("fabric-backend: sap-demo iceberg needs --workspace-id and --lakehouse-id (GUIDs)", file=sys.stderr)
        return 2
    kw = dict(prefix=a.prefix or "", tilde=a.tilde_names, namespace=a.namespace, full=a.full)
    try:
        r = sap_iceberg.run(a.workspace_id, a.lakehouse_id, **kw) if a.write else sap_iceberg.plan(a.workspace_id, a.lakehouse_id, **kw)
    except (ValueError, RuntimeError) as e:
        print(f"fabric-backend: {e}", file=sys.stderr)
        return 2
    if r["dry_run"]:
        print("catalog:", json.dumps(r["catalog"]))
        for t in r["tables"]:
            print(f"would create {t['identifier']} ({t['columns']} columns, {t['rows']} rows)")
        print(r["status"])
        print(r["next"])
        return 0
    for t in r["created"]:
        print(f"created {t['identifier']} ({t['rows']} rows)")
    for t in r["skipped_existing"]:
        print(f"skipped {t}: it exists, left as it is")
    print(r["next"])
    return 0


def cmd_analyze(a) -> int:
    from .graphs import analyze
    p = plan(_source(a), _keys_arg(a.keys))
    out = analyze(p)
    print(p.summary().splitlines()[0] + "; " + out["summary"])
    print("roles:")
    for t, r in out["roles"].items():
        print(f"  {t}: {r['role']}  ({r['why']})")
    print("most central: " + ", ".join(f"{x['table']} (pagerank {x['pagerank']}, betweenness {x['betweenness']}, in {x['in']}, out {x['out']})" for x in out["centrality"]["top"][:5]))
    for g in out["areas"]:
        print(f"area {g['name']}: {', '.join(g['tables'])}")
    print(out["ambiguity"]["note"])
    for e in out["inactive_relationships"]:
        print(f"  inactive: {e['source']}.{'+'.join(e['columns'])} -> {e['target']} [{e['rule']} {e['certainty']}]: {e['why']}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    return 0


def cmd_views(a) -> int:
    from .views import statements
    st = statements(plan(_source(a), _keys_arg(a.keys)), a.views_schema)
    print(st["schema_sql"] + ";\nGO")                               # CREATE VIEW must be alone in its batch (T-SQL)
    for v in st["views"]:
        print(f"-- {v['why']}")
        print(v["sql"] + ";\nGO")
    return 0


def cmd_demo(a) -> int:
    """The 20-minute demo: a local page on 127.0.0.1 (docs/DEMO-20-MIN.md). Without a source flag the page starts at
    step 1 and offers the choice there."""
    from . import demo_app
    session = demo_app.Session()
    if a.folder:
        session.connect("folder", a.folder, a.schema if a.schema != "dbo" else "data")
    elif a.odbc:
        session.connect("odbc", a.odbc, a.schema)
    elif a.columns:
        session.connect("columns", a.columns, a.schema)
    elif a.sample:
        session.connect("sample")
    return demo_app.serve(session, a.port, open_browser=not a.no_browser)


def cmd_create(a) -> int:
    from .platforms.local import odbc_connection          # pyodbc, optional
    execute = odbc_connection(a.odbc)
    out = create(a.workspace, a.source, a.name, execute=execute, schema=a.schema, writable=a.writable, dry_run=a.dry_run)
    print(out["plan"].summary())
    if a.dry_run:
        print(json.dumps(out["definition"], indent=2)[:2000])
    else:
        print(json.dumps(out["result"], indent=2))
        print(out.get("card", ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="fabric-backend")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("plan"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--mermaid"); s.add_argument("--json"); s.set_defaults(fn=cmd_plan)

    s = sub.add_parser("definition"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--name", required=True); s.add_argument("--workspace", required=True); s.add_argument("--source-item", required=True)
    s.add_argument("--source-type", default="SqlAnalyticsEndpoint"); s.add_argument("--writable", action="store_true")
    s.add_argument("--out", default="graphql.json"); s.set_defaults(fn=cmd_definition)

    s = sub.add_parser("deploy"); s.add_argument("definition"); s.add_argument("--workspace", required=True); s.set_defaults(fn=cmd_deploy)

    s = sub.add_parser("rayfin"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--connector", default="data"); s.add_argument("--source-type", default="SqlAnalyticsEndpoint")
    s.add_argument("--no-relationships", action="store_true"); s.add_argument("--page-table")
    s.add_argument("--out", default="."); s.set_defaults(fn=cmd_rayfin)

    s = sub.add_parser("ontology"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--name", required=True); s.add_argument("--workspace", required=True); s.add_argument("--source-item", required=True)
    s.add_argument("--source-name"); s.add_argument("--source-kind", default="Lakehouse"); s.add_argument("--sql-endpoint")
    s.add_argument("--out", default="."); s.set_defaults(fn=cmd_ontology)

    s = sub.add_parser("create"); s.add_argument("--workspace", required=True); s.add_argument("--source", required=True)
    s.add_argument("--name", required=True); s.add_argument("--odbc", required=True); s.add_argument("--schema", default="dbo")
    s.add_argument("--writable", action="store_true"); s.add_argument("--dry-run", action="store_true"); s.set_defaults(fn=cmd_create)

    s = sub.add_parser("semantic-model"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--name", required=True); s.add_argument("--sql-endpoint", required=True); s.add_argument("--source-name", required=True)
    s.add_argument("--source-kind", default="Lakehouse"); s.add_argument("--database"); s.add_argument("--schemas-enabled", action="store_true")
    s.add_argument("--out", default="."); s.set_defaults(fn=cmd_semantic_model)

    s = sub.add_parser("join-path"); s.add_argument("columns"); s.add_argument("start"); s.add_argument("end")
    s.add_argument("--keys"); s.add_argument("--schema", default="dbo"); s.set_defaults(fn=cmd_join_path)

    s = sub.add_parser("dictionary"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--source-name"); s.add_argument("--out", default="dictionary.md"); s.set_defaults(fn=cmd_dictionary)

    s = sub.add_parser("sap-verify", help="propose a status per SAP pack relationship from a saved validate_plan answer")
    s.add_argument("validation", help="the JSON validate_plan answered with detail=\"full\", saved to a file")
    s.add_argument("--where", required=True, help="what was checked, without naming a company: 'SAP S/4HANA sandbox, synthetic data'")
    s.add_argument("--when", required=True, help="the date of the run, YYYY-MM-DD")
    s.add_argument("--write", action="store_true", help="record the verified relationships in fabric_backend/packs/sap/*.json")
    s.set_defaults(fn=cmd_sap_verify)
    s = sub.add_parser("csn", help="read SAP CSN metadata (a .json/.csn file or folder); with --columns, plan with it")
    s.add_argument("csn", help="a CSN file exported from SAP Datasphere or compiled by CAP, or a folder of them")
    s.add_argument("--columns", help="an INFORMATION_SCHEMA.COLUMNS export of the tables the CSN describes")
    s.add_argument("--schema", default="dbo"); s.add_argument("--prefix", help="a prefix the landing put before every table name")
    s.add_argument("--json", help="write the summary or the plan's CSN report to this file"); s.set_defaults(fn=cmd_csn)

    s = sub.add_parser("migrate", help="Snowflake or Databricks metadata exports -> a migration plan for Fabric (dry run; reads local files)")
    s.add_argument("export", help="the folder (or JSON file) of the exports in docs/MIGRATE-DATABRICKS-SNOWFLAKE.md section 2")
    from .migrate.dbexport import on as _db_export_on, ENGINES as _db_engines   # DBEXP1: with KRUSGRAPH_DB_EXPORT=1 only
    s.add_argument("--source", required=True, choices=["snowflake", "databricks"] + (list(_db_engines) if _db_export_on() else []))
    s.add_argument("--schema", help="the schema to plan when the export holds more than one")
    s.add_argument("--target", default="lakehouse", choices=["lakehouse", "warehouse"])
    s.add_argument("--fabric-columns", help="INFORMATION_SCHEMA.COLUMNS of the landed tables in Fabric (plan on their names)")
    s.add_argument("--fabric-schema", help="the Fabric schema of --fabric-columns (default: --schema)")
    s.add_argument("--counting-sql", help="write the before (source) and after (Fabric) counting queries to this folder")
    s.add_argument("--before", help="the source query's result saved as CSV (metric,value)")
    s.add_argument("--after", help="the Fabric query's result saved as CSV (metric,value)")
    s.add_argument("--report", help="write the before/after report (Markdown) to this file")
    s.add_argument("--json", help="write the whole plan as JSON"); s.set_defaults(fn=cmd_migrate)
    from .migration_tools import on as _migration_on               # MIGREP1: with KRUSGRAPH_MIGRATION_TOOLS=1 only
    if _migration_on():
        s.add_argument("--migration-report", help="write the migration report (JSON and Markdown) to this folder")
        s.add_argument("--date", help="the date to put on the migration report, YYYY-MM-DD (no date otherwise)")
        s.add_argument("--decisions", help="review_plan's decisions as JSON [{item, review, reason}] for the report")
        s.add_argument("--build", help="a create tool's or verify_build's answer as JSON, for the report's built section")
    if _db_export_on():                                             # DBPATH1: count in the source before the move
        from .migrate.dbcount import LARGE as _large
        s.add_argument("--count-sql", help="sqlserver or postgres: write the counting script, in parts, to this folder")
        s.add_argument("--counts", action="append", help="the counting script's saved result: says per key and link holds, broken or not counted "
                                                       "(repeatable: large parts give a result of their own)")
        s.add_argument("--count-skip", action="append", metavar="TABLE", help="leave this table out of the counting script (repeatable)")
        s.add_argument("--count-max-rows", type=int, default=_large, metavar="N",
                       help="write parts that read a table over N estimated rows to files of their own (default %(default)s; 0: none)")
        s.add_argument("--count-skip-enforced", action="store_true", help="count only what the database does not enforce itself")

    if _db_export_on():                                             # DBEXP1: the read-only export script for the DBA
        s = sub.add_parser("db-export-sql", help="print the read-only export script for SQL Server or PostgreSQL (docs/DB-EXPORT.md)")
        s.add_argument("engine", choices=list(_db_engines)); s.set_defaults(fn=cmd_db_export_sql)

    s = sub.add_parser("sap-demo", help="write synthetic SAP-shaped tables as CSV files and a notebook to load them into Fabric; "
                                        "`mirror`: as an open mirroring landing zone; `iceberg`: as Iceberg tables in a lakehouse")
    s.add_argument("mode", nargs="?", choices=("mirror", "iceberg"), help="mirror: open mirroring landing-zone files (and, with "
                   "--landing-zone and --upload, send them); iceberg: native Iceberg tables via OneLake's Iceberg REST catalog")
    s.add_argument("--out", default="sap_demo", help="the folder to write to (mirror: sap_demo_landing)")
    s.add_argument("--prefix", default=None, help="table name prefix (lakehouse: sap_, so sap_vbak; mirror and iceberg: none, so VBAK)")
    s.add_argument("--format", choices=("csv", "parquet"), default="csv", help="mirror: the data file format (parquet needs pyarrow)")
    s.add_argument("--no-changes", action="store_true", help="mirror: no change files (by default KNA1 and VBAK get one)")
    s.add_argument("--schema-folder", help="mirror: put the tables in <name>.schema/ (a schema in the mirrored database)")
    s.add_argument("--tilde-names", action="store_true", help="mirror, iceberg: columns as TABLE~FIELD (VBAK~VBELN); read as VBELN since round TB3")
    s.add_argument("--landing-zone", help="mirror: the landing zone URL from the mirrored database's Home page (a dry run unless --upload)")
    s.add_argument("--upload", action="store_true", help="mirror: send the files with your own OneLake token; never deletes or overwrites")
    s.add_argument("--workspace-id", help="iceberg: the workspace GUID")
    s.add_argument("--lakehouse-id", help="iceberg: the lakehouse GUID (a lakehouse without schemas for the first run)")
    s.add_argument("--namespace", default="dbo", help="iceberg: the schema (namespace); dbo in a lakehouse without schemas")
    s.add_argument("--write", action="store_true", help="iceberg: create the tables (a dry run without it; needs PyIceberg)")
    s.add_argument("--notebook", help="write one self-contained notebook cell to this file instead (no CSV files to upload)")
    s.add_argument("--full", action="store_true", help="the SAP full demo: 45 tables, with procure to pay, finance and pricing")
    s.set_defaults(fn=cmd_sap_demo)
    s = sub.add_parser("dbt"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--source-name"); s.add_argument("--database"); s.add_argument("--legacy-arguments", action="store_true")
    s.add_argument("--out", default="schema.yml"); s.set_defaults(fn=cmd_dbt)

    s = sub.add_parser("analyze"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--json"); s.set_defaults(fn=cmd_analyze)

    s = sub.add_parser("views"); s.add_argument("columns"); s.add_argument("--keys"); s.add_argument("--schema", default="dbo")
    s.add_argument("--views-schema", default="krusgraph"); s.set_defaults(fn=cmd_views)

    s = sub.add_parser("demo", help="the 20-minute demo on a local page (127.0.0.1 only)")
    src = s.add_mutually_exclusive_group()
    src.add_argument("--sample", action="store_true", help="the synthetic shop schema"); src.add_argument("--folder", help="a folder of .csv / .xlsx files")
    src.add_argument("--odbc", help="an ODBC connection string (SQL Server, Azure SQL, Fabric SQL endpoint)"); src.add_argument("--columns", help="an INFORMATION_SCHEMA.COLUMNS export")
    s.add_argument("--schema", default="dbo"); s.add_argument("--port", type=int, default=8765); s.add_argument("--no-browser", action="store_true")
    s.set_defaults(fn=cmd_demo)

    a = ap.parse_args(argv)
    from .infer import PlanInputError
    try:
        return a.fn(a)
    except (PlanInputError, ValueError, OSError) as e:      # a typo in --keys, a missing or wrong file: one line, no traceback
        print(f"fabric-backend: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
