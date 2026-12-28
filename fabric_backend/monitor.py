"""The nightly drift monitor: a Fabric notebook and a pipeline that, every night, read the lakehouse's schema, compare
today's plan with the one saved last time, save today's, and send a short summary of what changed and what it
reaches by e-mail (the pipeline's Office 365 Outlook activity, sent by the customer's own Fabric; ALERT1) and, optionally,
to a Teams (or Power Automate) webhook the user sets on the pipeline in Fabric.

The notebook is thin: each cell calls a function in this module, so the logic is the library's (the same plan
inference, plan_drift's comparison with each GraphQL API's definition, lineage's reading of the workspace) and the
tests run it without Spark or Fabric. Nothing here talks to Fabric unless a notebook calls it.

  snapshot(plan)            today's plan as plain data: columns and types, keys and rules, relationships and rules
  diff(old, new)            tables, columns, types, keys and relationships added or removed since the last snapshot
  affected(...)             the objects that use the changed tables (lineage edges) and, per GraphQL API on the
                            source, what a re-run of create_backend would drop (drift.compare)
  summary_text / teams_message   the message; webhook_url is a notebook parameter, never in the code
  alert_recipients / email_condition   the default alert: an e-mail the pipeline sends, no Key Vault and no webhook
  load_last / save          the snapshots, one row per run, in krusgraph.plans (krusgraph_plans without schemas)
  notebook_cells / pipeline_content   the items create_drift_monitor creates

Sources (read 26 October 2026): fabric-rest-api-specs a96c37a dataPipeline/swagger.json (Items_CreateDataPipeline,
BackgroundJobs_ScheduleExecute; scopes DataPipeline.ReadWrite.All or Item.ReadWrite.All, and for the schedule also
DataPipeline.Execute.All or Item.Execute.All; a pipeline has at most 20 schedules) and common/job_scheduling.json
(DailyScheduleConfig); fabric-docs 0b9f0f8: notebookutils-credentials.md (getToken('pbi') for the Fabric REST API),
library-management.md and notebook-limitation.md (%pip in a pipeline run needs _inlineInstallationEnabled = true),
spark-data-warehouse-connector.md (synapsesql pass-through queries, used to read view dependencies). The Notebook
activity's JSON (type TridentNotebook) is not in the specification; it follows pipelines exported from Fabric.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from . import __version__ as _version
from .codegen import py_literal as _py_literal
from .drift import plan_snapshot as _plan_snapshot, snapshot_diff as _snapshot_diff

PLANS = ("krusgraph", "plans")                     # schema, table on a lakehouse with schemas
PLANS_FLAT = "krusgraph_plans"                     # the table on a lakehouse without schemas (left out of the snapshot)
# LEFT1: GitHub's archive of the ref, not git+https. The code is the same, and the package names no other package to install
# (pyproject.toml, dependencies = []); git fetched the whole repository, with the films under social/, which the archive
# leaves out (.gitattributes). The notebook imports only this library and what the runtime has (tests/test_drift_monitor.py).
LIBRARY = "https://github.com/Krusmaster/fabric-backend/archive/{ref}.zip"
# What a drafted notebook installs unless library_ref says otherwise: the tag of the release this server is (v and the
# package version). A tag names one state of the library, the one that drafted the notebook and saved its first plan,
# so a nightly run does not change behaviour because something was pushed that day; `main` moves with every push and
# stays an explicit choice. Each release is tagged (docs/PUBLISHING.md); without the tag the notebook's %pip fails.
DEFAULT_REF = f"v{_version}"


# ------------------------------------------------------------------ the plan as data ------------------------------

def snapshot(plan, exclude: tuple[str, ...] = (PLANS_FLAT,)) -> dict:
    """The snapshot the monitor keeps; the function moved into the engine (drift.plan_snapshot) in round n13."""
    return _plan_snapshot(plan, exclude)


diff = _snapshot_diff


def touched_tables(changes: dict) -> list[str]:
    """Tables whose change can break something downstream: removed, or with a column removed, retyped or a key changed."""
    names = set(changes.get("tables_removed", []))
    for k in ("columns_removed", "types_changed", "keys_changed"):
        names |= {x["table"] for x in changes.get(k, [])}
    names |= {r["source"] for r in changes.get("relationships_removed", [])}
    return sorted(names, key=str.lower)


def affected(changes: dict, edges: list[dict], api_drift: list[dict] | None = None) -> dict:
    """Objects that use the touched tables (lineage edges), and per GraphQL API what create_backend would drop."""
    from .lineage import impact_of_changes
    by_table = {t: objs for t, objs in impact_of_changes(edges, touched_tables(changes)).items() if objs}
    objects = sorted({(o["kind"], o["object"]) for objs in by_table.values() for o in objs})
    return {"by_table": by_table, "objects": [{"kind": k, "object": n} for k, n in objects],
            "graphql_apis": [a for a in (api_drift or []) if a.get("removed_columns") or a.get("tables_gone") or a.get("relationships_unsupported")]}


def api_drift(plan, definitions: dict[str, dict], workspace_id: str, source_id: str, source_type: str) -> list[dict]:
    """plan_drift's comparison (drift.compare) for each GraphQL API on this source: {api name: graphql-definition.json}."""
    from .drift import compare
    out = []
    for name, body in sorted(definitions.items()):
        if not any(ds.get("sourceItemId") in (None, source_id) for ds in body.get("datasources", [])):
            continue
        d = compare(plan, body, name, workspace_id, source_id, source_type)
        out.append({"api": name, "tables_gone": [g["table"] for g in d["tables_gone"]],
                    "removed_columns": [f"{c['table']}.{c['column']}" for c in d["removed_columns"]],
                    "relationships_unsupported": [f"{u['table']}.{u['field']} -> {u['target']}" for u in d["relationships_unsupported"]]})
    return out


_KIND_WORDS = {"graphql_api": "GraphQL API", "semantic_model": "semantic model", "view": "view", "data_agent": "data agent"}


def summary_lines(changes: dict, impact: dict | None = None) -> list[str]:
    impact = impact or {"by_table": {}, "objects": [], "graphql_apis": []}

    def users(table: str) -> str:
        objs = impact["by_table"].get(table) or []
        return (" — used by " + ", ".join(f"{_KIND_WORDS.get(o['kind'], o['kind'])} {o['object']}" for o in objs)) if objs else ""
    lines = []
    lines += [f"Table {t} disappeared{users(t)}." for t in changes["tables_removed"]]
    lines += [f"Column {c['column']} in table {c['table']} disappeared{users(c['table'])}." for c in changes["columns_removed"]]
    lines += [f"Column {c['column']} in table {c['table']} changed type from {c['from']} to {c['to']}{users(c['table'])}." for c in changes["types_changed"]]
    lines += [f"The key of {k['table']} changed from {'+'.join(k['from']) or 'none'} ({k['from_rule']}) to {'+'.join(k['to']) or 'none'} ({k['to_rule']})."
              for k in changes["keys_changed"]]
    lines += [f"Relationship {r['source']}.{'+'.join(r['columns'])} -> {r['target']} ({r['rule']}) is no longer inferred." for r in changes["relationships_removed"]]
    for a in impact.get("graphql_apis", []):
        parts = ([f"still maps {', '.join(a['removed_columns'])}"] if a["removed_columns"] else []) + \
                ([f"still has {', '.join(a['tables_gone'])}"] if a["tables_gone"] else []) + \
                ([f"would lose {', '.join(a['relationships_unsupported'])}"] if a["relationships_unsupported"] else [])
        lines.append(f"GraphQL API {a['api']} {'; '.join(parts)}: check plan_drift before running create_backend again.")
    if changes["tables_added"]:
        lines.append(f"New table(s): {', '.join(changes['tables_added'])}.")
    if changes["columns_added"]:
        lines.append(f"New column(s): {', '.join(c['table'] + '.' + c['column'] for c in changes['columns_added'])}.")
    if changes["relationships_added"]:
        lines.append(f"New relationship(s): {', '.join(r['source'] + '.' + '+'.join(r['columns']) + ' -> ' + r['target'] for r in changes['relationships_added'])}.")
    return lines


def summary_text(label: str, changes: dict, impact: dict | None = None, since: str | None = None) -> tuple[str, list[str]]:
    """(title, lines) for the message."""
    if changes.get("first_run"):
        return f"Drift monitor for {label}: first run", ["Today's plan is saved; tomorrow's run compares with it."]
    if not changes.get("changed"):
        return f"Drift monitor for {label}: no change" + (f" since {since}" if since else ""), ["The tables, columns, keys and relationships are as last time."]
    return f"Drift monitor for {label}: changes" + (f" since {since}" if since else ""), summary_lines(changes, impact)


def teams_message(title: str, lines: list[str]) -> dict:
    """An Adaptive Card message, the body a Teams "When a Teams webhook request is received" workflow posts to a channel;
    a Power Automate flow with an HTTP trigger can forward the same body as an e-mail."""
    body = [{"type": "TextBlock", "text": title, "weight": "Bolder", "size": "Medium", "wrap": True}]
    body += [{"type": "TextBlock", "text": line, "wrap": True, "spacing": "Small"} for line in lines[:30]]
    if len(lines) > 30:
        body.append({"type": "TextBlock", "text": f"... and {len(lines) - 30} more; the notebook's run output has all of them.", "wrap": True})
    return {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None,
                                                "content": {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                                                            "type": "AdaptiveCard", "version": "1.4", "body": body}}]}


def send(webhook_url: str, message: dict, post=None) -> int:
    """POST the message; raises on a failure so the pipeline run shows it (and the plan is not saved, so the next run
    reports the same changes again)."""
    if not webhook_url.lower().startswith("https://"):
        raise ValueError("webhook_url must be an https:// address (a Teams workflow or Power Automate HTTP trigger)")
    if post is None:
        import requests
        post = requests.post
    try:
        r = post(webhook_url, json=message, timeout=30)
    except Exception as e:  # noqa: BLE001 — the address carries its own secret (sig=...): never let it reach the run's error
        raise RuntimeError(f"the webhook could not be reached ({type(e).__name__}); the address is not shown") from None
    status = getattr(r, "status_code", 0)
    if status >= 300:
        raise RuntimeError(f"the webhook answered HTTP {status}")
    return status


# ------------------------------------------------------------------ ALERT1: the e-mail the pipeline sends ----------
#
# The default alert needs no Key Vault and no webhook: the pipeline gets an Office 365 Outlook activity (type
# Office365Email) inside an If Condition on the notebook's exit value. Krusgraph never sends it: the customer's own
# Fabric does, from the account of the Outlook connection chosen on the activity, only when a run found changes (or
# every night with notify = "always"). Nothing is sent when the items are created.
#
# Sources (Microsoft Learn, read 22 December 2026): "DataPipeline definition - Microsoft Fabric REST APIs" (activity
# types Office365Email and IfCondition; Office365Email typeProperties to, subject, body; externalReferences.connection;
# the activity fields state and onInactiveMarkAs; policy secureInput); "Office 365 Outlook activity - Microsoft
# Fabric" (a connection is chosen on the activity: user sign-in, workspace identity or service principal; "the
# content being sent from the email will be sent from your account"); "Expression language" (@activity('name').output,
# json()). Unverified: the notebook's exit value at output.result.exitValue (the Notebook activity page does not name
# it), and whether Fabric accepts an Office365Email activity without externalReferences when it is created Inactive.

EMAIL_OFF = ("off", "none", "no", "false")
EMAIL_ACTIVITY = "E-mail the summary"
EMAIL_CONDITION = "If the run found changes"
NOTEBOOK_ACTIVITY = "Check drift"
_ADDRESS = __import__("re").compile(r"^[^@\s;,<>\"']+@[^@\s;,<>\"']+\.[^@\s;,<>\"']+$")
_GUID = __import__("re").compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def is_address(value: str) -> bool:
    return bool(_ADDRESS.match(value or "")) and len(value) <= 254


def signed_in_address(claims: dict | None) -> str:
    """The signed-in user's own address from the checked token: preferred_username, else upn; "" when neither looks
    like an address (a guest's upn in the #EXT# form is not one)."""
    for key in ("preferred_username", "upn"):
        value = str((claims or {}).get(key) or "").strip()
        if is_address(value) and "#EXT#" not in value.upper():
            return value
    return ""


def alert_recipients(given: str | None, signed_in: str) -> tuple[str, str]:
    """(to, where) for the e-mail activity. given None or "": the signed-in user's own address (where "signed_in"; ""
    and where "none" when the token has none); one of EMAIL_OFF: no e-mail (where "off"); else one to five addresses
    separated by ";" (where "given"). Raises PlanInputError on anything else."""
    text = (given or "").strip()
    if not text:
        return (signed_in, "signed_in") if signed_in else ("", "none")
    if text.lower() in EMAIL_OFF:
        return "", "off"
    parts = [p.strip() for p in text.replace(",", ";").split(";") if p.strip()]
    if not 1 <= len(parts) <= 5 or not all(is_address(p) for p in parts):
        from .infer import PlanInputError
        raise PlanInputError('alert_email: one to five e-mail addresses separated by ";", or "off" for no e-mail')
    return ";".join(parts), "given"


def check_connection(connection_id: str | None) -> str:
    value = (connection_id or "").strip()
    if value and not _GUID.match(value):
        from .infer import PlanInputError
        raise PlanInputError("alert_connection: the id (a GUID) of an Office 365 Outlook connection in Fabric (Settings, "
                             "Manage connections and gateways), or leave it out and choose the connection on the activity")
    return value


def _exit(field: str) -> str:
    return f"json(activity('{NOTEBOOK_ACTIVITY}').output.result.exitValue).{field}"


def email_activity(connection_id: str = "") -> dict:
    """The Office365Email activity: to is the pipeline parameter alert_email, subject and body the notebook's exit
    value. Without a connection it is created Inactive (marked Succeeded, so the run is not affected) until the owner
    chooses the Outlook connection on the activity and sets it Active."""
    act = {"name": EMAIL_ACTIVITY, "type": "Office365Email", "dependsOn": [],
           "policy": {"timeout": "0.00:10:00", "retry": 0, "retryIntervalInSeconds": 30, "secureOutput": False, "secureInput": True},
           "typeProperties": {"to": "@pipeline().parameters.alert_email",
                              "subject": "@" + _exit("title"),
                              "body": "@" + _exit("body")}}
    if connection_id:
        act["externalReferences"] = {"connection": connection_id}
    else:
        act["state"] = "Inactive"
        act["onInactiveMarkAs"] = "Succeeded"
    return act


def email_condition(connection_id: str = "") -> dict:
    """The If Condition after the notebook: true when the address is set and the notebook said alert (something
    changed, or notify = "always"); its one activity is email_activity."""
    return {"name": EMAIL_CONDITION, "type": "IfCondition",
            "dependsOn": [{"activity": NOTEBOOK_ACTIVITY, "dependencyConditions": ["Succeeded"]}],
            "typeProperties": {"expression": {"value": "@and(not(empty(pipeline().parameters.alert_email)), bool(" + _exit("alert") + "))",
                                              "type": "Expression"},
                               "ifTrueActivities": [email_activity(connection_id)], "ifFalseActivities": []}}


def email_body(lines: list[str]) -> str:
    """The e-mail's body as the notebook writes it into its exit value (the same expression, inline there so the
    notebook needs nothing new from the library): the summary's first 30 lines."""
    return "\n".join("- " + line for line in lines[:30])


def alert_setup(to: str, where: str, connection_id: str = "") -> dict:
    """The dry run's alert block: who gets the e-mail, the exact activity, and what is left to do in Fabric."""
    if where == "off":
        return {"kind": "off", "summary": "No e-mail activity (alert_email=\"off\"); webhook_url on the pipeline still works as before."}
    if not to:
        return {"kind": "off", "summary": "No e-mail activity: the sign-in has no address (preferred_username or upn). "
                                          "Pass alert_email to add one; webhook_url on the pipeline still works as before."}
    steps = [] if connection_id else [
        f"Open the pipeline, then the activity {EMAIL_ACTIVITY!r} inside {EMAIL_CONDITION!r}: under Settings choose or create "
        "an Office 365 Outlook connection (your own sign-in), then set the activity to Active. Until then it is Inactive "
        "and the run is not affected."]
    return {"kind": "email", "to": to, "to_from": {"signed_in": "your sign-in (preferred_username or upn)", "given": "alert_email"}[where],
            "edit": "Pass alert_email to change it, or alert_email=\"off\" for none; in Fabric it is the pipeline parameter alert_email.",
            "when": "Only when a run finds changes (or every night with notify = \"always\"); nothing is sent when the items are created.",
            "sent_by": "Your own Fabric sends it, from the account of the Outlook connection on the activity. Krusgraph never sends e-mail.",
            "connection": connection_id or "not set: choose it on the activity",
            "activity": email_condition(connection_id),
            "set_up_in_fabric": steps,
            "also": "webhook_url on the pipeline (a Teams workflow or Power Automate trigger) still works and can be set as well."}


# ------------------------------------------------------------------ in the notebook ------------------------------

def plans_table(schemas_enabled: bool) -> str:
    return f"`{PLANS[0]}`.`{PLANS[1]}`" if schemas_enabled else f"`{PLANS_FLAT}`"


def load_last(spark, table: str, source_key: str) -> tuple[dict | None, str | None]:
    """The snapshot saved by the last run for this source, and when it was taken; (None, None) the first time. The last
    run is the one with the highest run number, then the latest taken_at, so two runs in the same second never swap
    places; rows saved before the run column existed count as older than any numbered row."""
    from pyspark.sql import functions as F
    if not spark.catalog.tableExists(table):
        return None, None
    rows = spark.read.table(table).filter(F.col("source") == source_key)
    order = ([F.col("run").desc_nulls_last()] if "run" in rows.columns else []) + [F.col("taken_at").desc()]
    rows = rows.orderBy(*order).limit(1).collect()
    if not rows:
        return None, None
    return json.loads(rows[0]["plan_json"]), str(rows[0]["taken_at"])[:16] + " UTC"


def save(spark, table: str, source_key: str, snap: dict, changes: dict, taken_at, fmt: str = "delta") -> None:
    """Append today's snapshot as the source's next run number (one row per run; nothing is ever deleted). The number
    orders the runs whatever the clock says; two runs started at once may share it, and taken_at breaks that tie.
    A plans table from before the run column gets it added (mergeSchema); its old rows have no number."""
    from pyspark.sql import functions as F
    if "." in table and table.startswith("`krusgraph`"):
        spark.sql("CREATE SCHEMA IF NOT EXISTS `krusgraph`")
    run = 1
    if spark.catalog.tableExists(table):
        saved = spark.read.table(table)
        if "run" in saved.columns:
            run = (saved.filter(F.col("source") == source_key).agg(F.max("run")).collect()[0][0] or 0) + 1
    row = [(source_key, snap.get("schema"), taken_at, json.dumps(snap, sort_keys=True), bool(changes.get("changed")),
            json.dumps({k: len(v) for k, v in changes.items() if isinstance(v, list)}), run)]
    (spark.createDataFrame(row, "source string, schema string, taken_at timestamp, plan_json string, changed boolean, counts string, "
                                "run bigint")
     .write.format(fmt).mode("append").option("mergeSchema", "true").saveAsTable(table))


def read_view_usage(spark, lakehouse: str):
    """INFORMATION_SCHEMA.VIEW_TABLE_USAGE through the Spark connector for Fabric Data Warehouse (pass-through query on
    the lakehouse's SQL analytics endpoint); None when the connector cannot read it (views are then left out)."""
    from .lineage import VIEW_USAGE_SQL
    try:
        import com.microsoft.spark.fabric  # noqa: F401  # type: ignore
        from com.microsoft.spark.fabric.Constants import Constants  # type: ignore
        return [r.asDict() for r in spark.read.option(Constants.DatabaseName, lakehouse).synapsesql(VIEW_USAGE_SQL).collect()]
    except Exception:  # noqa: BLE001 — not every runtime has the connector; the summary says views were not read
        return None


def graphql_definitions(workspace_id: str, headers: dict, items=None, read=None) -> dict[str, dict]:
    """{name: graphql-definition.json} of every API for GraphQL item in the workspace that can be read."""
    from . import lineage
    items = items or lineage.rest_items
    read = read or lineage.rest_graphql_definition
    out = {}
    try:
        listed = items(workspace_id, headers)
    except Exception:  # noqa: BLE001 — lineage.workspace_edges reports the listing failure; here nothing is compared
        return out
    for it in listed:
        if it.get("type") == "GraphQLApi":
            try:
                out[it.get("displayName")] = read(workspace_id, it["id"], headers)
            except Exception:  # noqa: BLE001 — lineage reports unreadable items; here they are simply not compared
                continue
    return out


# ------------------------------------------------------------------ the items create_drift_monitor creates ---------

def _py(value) -> str:
    return "None" if value is None else ("True" if value is True else "False" if value is False else _py_literal(value))


_REF = __import__("re").compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")


def notebook_cells(source: dict, library_ref: str | None = None) -> list[tuple[str, str]]:
    """source: workspace_id, item_id, item_name, schema, schemas_enabled, source_id (SQL endpoint), source_type.
    library_ref None is DEFAULT_REF."""
    library_ref = DEFAULT_REF if library_ref is None else library_ref
    if not _REF.match(library_ref or "") or ".." in library_ref:      # no ".." in a Git ref either; in a path it would leave the repository
        from .infer import PlanInputError
        raise PlanInputError("library_ref: a branch, tag or commit of github.com/Krusmaster/fabric-backend (letters, digits, . _ / -)")
    label = f"{source['item_name']}.{source['schema']}"
    intro = (f"# Drift monitor for {label}\n\n"
             "Generated by Krusgraph. Every night (see the pipeline) it reads the lakehouse's tables, infers today's plan with "
             "the same rules as the MCP tools, compares it with the plan saved by the last run, saves today's, and sends a short "
             "summary of what changed and which GraphQL APIs, semantic models, views and data agents use the changed tables to "
             "the webhook set on the pipeline (parameter webhook_url). No secret is stored in this notebook.")
    pip = f'%pip install "fabric-backend @ {LIBRARY.format(ref=library_ref)}" --quiet'
    params = ('webhook_url = ""    # a Teams workflow or Power Automate HTTP trigger; set it on the pipeline in Fabric\n'
              'notify = "changes"  # "changes": only when something changed; "always": every night')
    setup = (
        "import json\nfrom datetime import datetime, timezone\n\n"
        "from fabric_backend import monitor\nfrom fabric_backend.infer import plan\nfrom fabric_backend.schema import Schema\n\n"
        "SOURCE = {\n" + ",\n".join(f"    {_py_literal(k)}: {_py(v)}" for k, v in source.items()) + "\n}\n"
        f"LABEL = {_py(label)}\n"
        f"PLANS_TABLE = monitor.plans_table({_py(bool(source['schemas_enabled']))})\n"
        "SOURCE_KEY = f\"{SOURCE['item_id']}/{SOURCE['schema']}\"\n"
        "RUN_AT = datetime.now(timezone.utc)")
    read = ("# 1. Today's plan: the tables and columns in the Spark catalog, keys and relationships by the rules K0–K5 and R0–R4 (R5, which counts rows, runs in the hosted tools, not here).\n"
            "schema = Schema.from_spark(spark, SOURCE['schema'], SOURCE['schema'] if SOURCE['schemas_enabled'] else None)\n"
            "today_plan = plan(schema)\n"
            "today = monitor.snapshot(today_plan)\n"
            "print(today_plan.summary())")
    compare = ("# 2. Compare with the plan the last run saved.\n"
               "last, since = monitor.load_last(spark, PLANS_TABLE, SOURCE_KEY)\n"
               "changes = monitor.diff(last, today)")
    reach = ("# 3. What the changes reach: objects in the workspace that use the changed tables (lineage), and per GraphQL API\n"
             "#    what a re-run of create_backend would drop (plan_drift). Read with the identity that runs the notebook.\n"
             "impact = None\n"
             "if changes['changed']:\n"
             "    headers = {'Authorization': 'Bearer ' + notebookutils.credentials.getToken('pbi')}\n"
             "    from fabric_backend import lineage\n"
             "    item = {'id': SOURCE['item_id'], 'displayName': SOURCE['item_name'], 'sql_db': SOURCE.get('sql_db') or SOURCE['item_name'],\n"
             "            'sql_endpoint_id': SOURCE['source_id']}\n"
             "    views = monitor.read_view_usage(spark, SOURCE['item_name'])\n"
             "    edges, skipped = lineage.workspace_edges(SOURCE['workspace_id'], item, SOURCE['schema'], set(monitor.touched_tables(changes)), headers, views)\n"
             "    apis = monitor.api_drift(today_plan, monitor.graphql_definitions(SOURCE['workspace_id'], headers),\n"
             "                             SOURCE['workspace_id'], SOURCE['source_id'], SOURCE['source_type'])\n"
             "    impact = monitor.affected(changes, edges, apis)\n"
             "    if views is None:\n"
             "        print('Views were not read (the Fabric Data Warehouse connector is not available in this runtime).')\n"
             "    if skipped:\n"
             "        print('Could not read:', skipped)")
    tell = ("# 4. Tell someone: only when something changed (or every night with notify = \"always\"). A failed webhook\n"
            "#    stops the run before the plan is saved, so tomorrow's run reports the same changes again.\n"
            "title, lines = monitor.summary_text(LABEL, changes, impact, since)\n"
            "print(title)\nfor line in lines:\n    print('-', line)\n"
            "alert = bool(changes['changed'] or notify == 'always')\n"
            "if webhook_url and alert:\n"
            "    monitor.send(webhook_url, monitor.teams_message(title, lines))\n"
            "# The e-mail (alert_email on the pipeline) is sent by the pipeline's Office 365 Outlook activity after this\n"
            "# notebook, from this run's exit value; no address is in this notebook.")
    keep = ("# 5. Save today's plan (one row per run in the plans table; nothing is deleted) and hand the summary to the pipeline.\n"
            "monitor.save(spark, PLANS_TABLE, SOURCE_KEY, today, changes, RUN_AT)\n"
            "result = {'changed': changes['changed'], 'first_run': changes['first_run'], 'title': title, 'lines': lines,\n"
            "          'alert': alert, 'body': '\\n'.join('- ' + line for line in lines[:30])}\n"
            "try:\n    notebookutils.notebook.exit(json.dumps(result))\nexcept NameError:\n    print(json.dumps(result))")
    from . import hardening_c as _hardening
    if _hardening.alert_guard():                       # SEC4c: KRUSGRAPH_ALERT_GUARD, the e-mail's body as text
        keep = keep.replace("monitor.save(", "import html\nmonitor.save(", 1).replace(
            "'body': '\\n'.join('- ' + line for line in lines[:30])", _hardening.body_expression(), 1)
    return [("markdown", intro), ("code", pip), ("parameters", params), ("code", setup), ("code", read), ("code", compare),
            ("code", reach), ("code", tell), ("code", keep)]


def pipeline_content(notebook_id: str, workspace_id: str, label: str, alert_email: str = "", alert_connection: str = "") -> dict:
    """pipeline-content.json: one Notebook activity that runs the monitor with the pipeline's parameters. The webhook
    address is a pipeline parameter with an empty default that the user sets in Fabric; secureInput keeps it out of
    the run history. With alert_email (ALERT1) the pipeline also gets the parameter alert_email (that address as its
    default) and email_condition after the notebook; without it the content is exactly what it was before ALERT1."""
    content = _pipeline_content(notebook_id, workspace_id, label)
    if alert_email:
        props = content["properties"]
        props["description"] = (f"Krusgraph drift monitor for {label}: runs the monitor notebook and, when it finds changes, "
                                 "e-mails alert_email through the Office 365 Outlook activity; webhook_url is optional.")
        props["activities"].append(email_condition(alert_connection))
        props["parameters"]["alert_email"] = {"type": "string", "defaultValue": alert_email}
    return content


def _pipeline_content(notebook_id: str, workspace_id: str, label: str) -> dict:
    def param(name):
        return {"value": {"value": f"@pipeline().parameters.{name}", "type": "Expression"}, "type": "string"}
    return {"properties": {
        "description": f"Krusgraph drift monitor for {label}: runs the monitor notebook; set webhook_url under Parameters.",
        "activities": [{
            "name": NOTEBOOK_ACTIVITY, "type": "TridentNotebook", "dependsOn": [],
            # no retry: a run that sent its message and then failed to save would send it again; the next night reports anyway
            "policy": {"timeout": "0.01:00:00", "retry": 0, "retryIntervalInSeconds": 300, "secureOutput": False, "secureInput": True},
            "typeProperties": {"notebookId": notebook_id, "workspaceId": workspace_id,
                               "parameters": {"webhook_url": param("webhook_url"), "notify": param("notify"),
                                              "_inlineInstallationEnabled": {"value": True, "type": "bool"}}}}],
        "parameters": {"webhook_url": {"type": "string", "defaultValue": ""}, "notify": {"type": "string", "defaultValue": "changes"}}}}


def schedule_body(at: str = "02:00", time_zone: str = "W. Europe Standard Time", start: date | None = None) -> dict:
    """POST .../dataPipelines/{id}/jobs/execute/schedules: daily at `at` (hh:mm) in `time_zone` (a Windows time zone id),
    from tomorrow for ten years (the end is required)."""
    start = start or (date.today() + timedelta(days=1))
    end = start + timedelta(days=3650)
    return {"enabled": True, "configuration": {"type": "Daily", "startDateTime": f"{start.isoformat()}T00:00:00",
                                               "endDateTime": f"{end.isoformat()}T23:59:00", "localTimeZoneId": time_zone, "times": [at]}}


def library_note(library_ref: str | None = None) -> str:
    """One sentence on what the notebook installs, for the drafting tools' answers."""
    library_ref = DEFAULT_REF if library_ref is None else library_ref
    where = "This library is installed from GitHub's archive with %pip (allowed in pipeline runs by _inlineInstallationEnabled)"
    if library_ref == DEFAULT_REF:
        return (f"{where} at the tag {library_ref}, this server's version, so every night runs the code that drafted the notebook; "
                "the install fails if that tag is not on GitHub. library_ref=\"main\" follows main instead, or names another tag or a commit.")
    if library_ref == "main":
        return f"{where} from main, which moves with every push: each night installs what was pushed last. The default is the tag {DEFAULT_REF}."
    return f"{where} at {library_ref}. The default is the tag {DEFAULT_REF}, this server's version."


# ------------------------------------------------------------------ BL14: the proven rules, every night ------------

def daily_rules_cells(rule_set: dict, label: str) -> list[tuple[str, str]]:
    """BL14 (P-27): the nightly rules notebook. Plain Python on spark, no %pip and no import of this library: the code
    (health.ALERT_CODE and health.RULES_CODE) and the rule set (health.daily_rules) are written into it verbatim. Each
    run appends one row per rule to `krusgraph`.`health` (check "proven": the rule id, pass or fail, the count, the
    time; never a row value), says per rule what changed against the last run, and, when a rule broke, posts which rule
    and since when to the owner's webhook (its address a Key Vault secret, as the pipeline's alert). Nothing here runs
    in Fabric unless the owner imports and schedules the notebook."""
    from . import health
    rules = rule_set["rules"]
    intro = (f"# Daily rules for {label}\n\n"
             "Generated by Krusgraph from a validated plan. Every run checks the rules that plan proved against the rows: "
             f"{len(rules)} rule(s) (keys that stay unique, links whose orphans stay at or below what was counted, header amounts "
             "that stay at their level). One row per rule goes to the health table, with the last run's count beside it; a "
             "rule that breaks is sent to the webhook with since when. Plain Python, no %pip. No secret is stored here."
             + ("\n\nNot checked, because nothing proved them: " + "; ".join(f"{n['id']} ({n['why']})" for n in rule_set["not_rules"])
                if rule_set.get("not_rules") else ""))
    params = health.ALERT_PARAMS_TEXT + '\nTABLE_FORMAT = "delta"   # the health table is a Delta table; leave as it is'
    code = ("# BL14: the rule runner, the health table's write and the alert (no library, the standard library only).\n"
            + health.ALERT_CODE + "\n" + health.RULES_CODE)
    data = (f"HEALTH = {health._py({k: rule_set[k] for k in ('table', 'plan_id', 'schema_fingerprint')})}\n"
            f"RULES = {health._py(rules)}\n"
            f"LABEL = {_py_literal(label)}")
    run = ("# Run every rule, keep one row per rule, say what changed, and alert on a break with since when.\n"
           + health.RUN_CONTEXT + "\n\n"
           "def execute(sql):\n    return [r.asDict() for r in spark.sql(sql).collect()]\n\n"
           "last = last_rules_run(execute, spark.catalog.tableExists, HEALTH['table'], HEALTH['plan_id'], HEALTH_CTX['run_id'])\n"
           "rows = run_rules(RULES, execute, HEALTH_CTX, last)\n"
           "since = {r['rule']: broken_since(execute, spark.catalog.tableExists, HEALTH['table'], HEALTH['plan_id'], r['rule'],\n"
           "                                 HEALTH_CTX['checked_at']) for r in rows if r['status'] == 'fail'}\n"
           "write_health(spark, HEALTH['table'], rows, TABLE_FORMAT)\n"
           "for r in rows:\n"
           "    print(f\"{r['status'].upper():4} {r['rule']}: {r['count']} (last run {r['baseline']}); {change(r, last)}\")\n"
           "lines = rule_lines(RULES, rows, last, since)\n"
           "title = rules_title(LABEL, rows)\n"
           "print(title)\n"
           "for line in lines:\n    print(line)\n"
           "print(alert(title, rows, ALERT_KEY_VAULT, ALERT_SECRET_NAME, ALERT_ON, _get_secret, lines=lines))")
    return [("markdown", intro), ("parameters", params), ("code", code), ("code", data), ("code", run)]
