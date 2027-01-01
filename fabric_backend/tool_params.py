"""Parameter types of the remote server's tools, with the description each one carries in tools/list
(inputSchema.properties.*.description). The types are exactly the ones the tools had before; only the descriptions are
new. Shared parameters are defined once here and used by every tool that takes them; parameters with a meaning of their
own in one tool are defined next to the shared ones under that tool's name. tests/test_tool_descriptions.py fails when
a parameter has no description."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field


def _d(text: str):
    return Field(description=text)


# ------------------------------------------------------------------ shared ---------------------

Workspace = Annotated[str, _d('Fabric workspace, name or id.')]
Source = Annotated[str, _d('Lakehouse, warehouse or SQL database, name or id.')]
Schema = Annotated[str, _d('Schema in the source. Default "dbo".')]
PlanSchema = Annotated[str | None, _d(
    'Schema in the source; leave it out unless the user named one. Default: the only schema with tables; when the '
    'source has several, the answer lists them and asks which (choose_schema), and nothing is planned.')]
Keys = Annotated[dict[str, list[str]] | None, _d(
    'Primary keys replacing the inferred ones. Default: inferred. Example: {"order_items": ["order_id", "line_no"]}.')]
Confirmed = Annotated[list[dict] | None, _d(
    'Relationships the user confirmed. Example: [{"source": "orders", "source_cols": '
    '["ship_to_id"], "target": "addresses", "target_cols": ["address_id"]}].')]
TablesShown = Annotated[list[str] | None, _d('Table names or globs to show. Default all. Example: ["sales_*"].')]
TablesOnly = Annotated[list[str] | None, _d('Exact table names to include. Default all.')]
Detail = Annotated[str, _d('"auto" (default: full up to 60 tables, else summary), "full" or "summary".')]
ValidateDetail = Annotated[str, _d('"summary" (default) or "full" (every check).')]
Profile = Annotated[bool | dict, _d('true adds per column of the checked tables: NULL share, distinct count, number '
                                   'min/max below/above zero or {"numbers": [lo, hi], "dates": [from, to]}. Never '
                                   'values. Default false.')]   # RCPT1: shorter, for Receipt
MaxItems = Annotated[int, _d('Cap on counting queries, 1–200. Default 60.')]   # RCPT1: shorter, for Receipt
CsnPath = Annotated[str | None, _d('SAP CSN file or folder in Files. Default Files/krusgraph/csn/.')]
CheckTables = Annotated[list[str] | None, _d('Names or globs: count only their keys and links. Default all.')]
ResumeFrom = Annotated[int, _d('The resume_from of an answer cut by time or max_items. Default 0.')]
SqlSums = Annotated[bool, _d('true: also lists SQL views that SUM a header amount over its line table (definitions '
                             'only), and views not read. Default false.')]   # AG1: shorter, for CheckQuery
Fixes = Annotated[bool, _d('true: a fix per finding; applies nothing.')]
CheckQuery = Annotated[str | None, _d('A SELECT to check against the plan (not run).')]   # AG1: query_check.py
Review = Annotated[dict | str | None, _d('With fixes: a review_plan file.')]
OssieText = Annotated[str | None, _d('Ossie or semantic view YAML: counts its declared keys and links.')]   # OSSIE2
AsOssie = Annotated[bool, _d('true: the plan as an Ossie YAML file.')]   # OSSIE2
Comments = Annotated[bool, _d('true returns a notebook draft that sets empty table and column comments.')]   # DESC1
Receipt = Annotated[bool, _d('true adds krusgraph-receipt.md: each number with its SQL.')]   # RCPT1
AcceptedFixes = Annotated[list | None, _d('Ids from validate_plan(fixes=true).')]
DryRun = Annotated[bool, _d(
    'true (default) returns what would be created and the REST calls, changing nothing; false creates or updates.')]
RefreshOnce = Annotated[bool, _d('true: refresh the model once (dry_run=false). Default false.')]
PreviewAnswers = Annotated[bool, _d('true (dry run): each measure counted on the rows now, sums and counts only, no row values.')]
VerifyItems = Annotated[dict[str, str], _d(
    'Built items by kind (semantic_model, report, ontology, api, pipeline, app). Example: {"report": "shop_report"}.')]
VerifySourceWorkspace = Annotated[str, _d('Source workspace, if not `workspace`.')]
CreateCheck = Annotated[str, _d('After a create answered started: its operation id, or "name". Reads how it went; creates nothing.')]
ConfirmToken = Annotated[str, _d(
    'With dry_run=false: the confirm_token of the dry run the user said yes to (operator switch KRUSGRAPH_CONFIRM_WRITES).')]   # CONFIRM1
ShowPersonalData = Annotated[bool, _d(
    'true includes columns named like personal data; false (default) masks or omits them.')]
Api = Annotated[str, _d('API for GraphQL item, name or id (list_sources: graphql_apis).')]
Writable = Annotated[bool, _d('true includes create, update and delete mutations in the API; false (default) gives a '
                              'read-only API. Example: true.')]
SilverSchema = Annotated[str, _d('Lakehouse schema with the silver tables create_silver_notebook writes. Default '
                                 '"silver".')]
GoldSchema = Annotated[str, _d('Lakehouse schema for the gold views. Default "gold". Example: "gold".')]
# SM6 (G2): one lakehouse per layer in one workspace; empty keeps today's behaviour (a lakehouse source writes into itself)
TargetLakehouse = Annotated[str, _d('Lakehouse of this workspace for the silver tables. Default "": the source lakehouse.')]
GoldLakehouse = Annotated[str, _d('Lakehouse of this workspace for the gold views. Default "": where silver goes.')]
# WB2 (#54): where an output that reads silver or gold reads them; empty means "not given" (layer_schemas.resolve)
ReadSilverSchema = Annotated[str, _d('Schema of the silver tables read. Default "": the pipeline\'s, else "silver".')]
ReadGoldSchema = Annotated[str, _d('Schema of the gold views read. Default "": the pipeline\'s, else "gold".')]
LayerPipeline = Annotated[str, _d('Pipeline whose schemas to use. Default "": this source\'s Krusgraph pipeline.')]
ViewsSchema = Annotated[str, _d('Schema the T-SQL views go into; created if missing. Default "krusgraph". Example: '
                                '"reporting".')]
OrderBy = Annotated[dict[str, str] | None, _d(
    '{table: column} deciding which duplicate row is kept (the latest wins). Default: a column named like updated_at. '
    'Example: {"orders": "modified_at"}.')]
Validate = Annotated[bool, _d('true runs validate_plan\'s counting queries and includes the counts; false (default) '
                              'reads metadata only.')]
Topics = Annotated[bool, _d('true: topic drafts and AI instructions for Copilot (preview) instead; best with validate=true. '
                            'Default false.')]      # TOPICS1: listed with KRUSGRAPH_TOPICS only
At = Annotated[str, _d('Daily run time, hh:mm in time_zone. Default "02:00". Example: "05:30".')]
TimeZone = Annotated[str, _d('Windows time zone id for `at`. Default "W. Europe Standard Time". Example: "UTC".')]
LibraryRef = Annotated[str | None, _d('Git tag, branch or commit of fabric-backend that the notebook installs. Default: '
                                      'the tag of this server\'s version. Example: "main".')]


def _name(item: str, example: str, default: str | None = None) -> Field:
    tail = f' Default "{default}".' if default is not None else ""
    return _d(f'Display name of the {item}; an existing item with this name is updated in place.{tail} '
              f'Example: "{example}".')


# ------------------------------------------------------------------ per tool -------------------

Mermaid = Annotated[bool, _d('false leaves the Mermaid ER diagram out. Default true.')]
Drawio = Annotated[str, _d('map, model or flow: that diagram as a draw.io file.')]   # n228
Decisions = Annotated[list[dict] | None, _d(
    'Review decisions, [{"item", "review", "reason"}]; review is accepted, rejected, open or proposed; item ids are '
    'in the file. Default: none. Example: [{"item": "rel:orders.ship_to_id>addresses", "review": "accepted", '
    '"reason": "checked with sales"}].')]
Previous = Annotated[dict | str | None, _d(
    'An earlier file from review_plan (object or JSON text); its decisions are applied again and checks on changed '
    'tables become stale. Default: none. Example: the "file" of the last answer.')]
SampleTable = Annotated[str, _d('Table to read, by name. Example: "orders".')]
SampleN = Annotated[int, _d('Number of rows, 1–20. Default 10. Example: 5.')]
BackendName = Annotated[str, _name("API for GraphQL item", "shop_api")]
AllowRemovals = Annotated[bool, _d(
    'true lets an update drop relationships the existing API has; false (default) writes nothing and lists them '
    'instead. Example: true.')]
CreateBackendTables = Annotated[list[str] | None, _d(
    'Exact table names the API exposes; the plan is still made from the whole schema. Default: all tables. Example: '
    '["orders", "customers"].')]
Connector = Annotated[str, _d('Connector name. Default "data".')]
# WS2: short on purpose, paid for by the two texts above and below (the read-only listing's cap)
RayfinAuth = Annotated[str, _d('"delegated", or "application": every viewer reads as the owner.')]
RayfinRelationships = Annotated[bool, _d('false leaves out the @one/@many fields. Default true.')]
CheckRows = Annotated[bool, _d(
    'true: with row counts. Default false.')]
DomainCut = Annotated[dict[str, list[str]] | None, _d('Your own {domain: [tables]}, kept as given. Default: proposed.')]
OntologyDraftName = Annotated[str, _d('Name of the ontology in the draft. Default "ontology". Example: "shop_ontology".')]
OntologyName = Annotated[str, _name("ontology item", "shop_ontology")]
ModelDraftName = Annotated[str, _d('Name of the semantic model in the draft. Default "semantic_model". Example: '
                                   '"shop_model".')]
ModelName = Annotated[str, _name("semantic model item", "shop_model")]
ModelRoles = Annotated[list[str] | None, _d(
    'Row-level security roles to add, by the column each filters on, from the dry run\'s role_candidates. Default none: '
    'the roles are only listed, nothing is added. Example: ["BUKRS"].')]
# OSSMIG2: create_semantic_model's metrics and migration_compare's by, listed with KRUSGRAPH_MIGRATION_METRICS only (migrate/metrics.py)
ModelMetrics = Annotated[dict | None, _d(
    'Semantic-layer files as {file name: text}; their metrics become measures. Optional "replace" and "skip": measure names.')]
MigBy = Annotated[str | None, _d('Also compare each translated metric per value of this landed column: "table.column".')]
ReportModel = Annotated[str, _d('Semantic model the report is bound to, name or id (as create_semantic_model named it). '
                                'Example: "shop_model".')]
ReportName = Annotated[str, _d('Display name of the report; a report of this name in the workspace is left alone and the call '
                               'refused. Example: "shop_report".')]
EmptyPage = Annotated[bool, _d('true creates the report with one blank page and reads nothing of the model; false (default) '
                              'draws a page from its measures and columns. Example: false.')]
CompareModel = Annotated[str, _d('Existing semantic model in the workspace, by name or id. Default "" (only with '
                                 'tmdl). Example: "Sales model".')]
CheckData = Annotated[bool, _d('true counts the plan\'s keys and relationships and the model\'s extra links against the '
                               'rows; false (default) compares metadata only. Example: true.')]
Tmdl = Annotated[dict[str, str] | None, _d(
    '{path: text} of the model\'s TMDL files (as in a PBIP folder or Git), read instead of fetching the model. '
    'Default: none. Example: {"definition/relationships.tmdl": "relationship …"}.')]
MoveModel = Annotated[str, _d('Import semantic model, name or id. Default "" (then tmdl).')]     # MIGDL1: short, for the listing cap
MoveTmdl = Annotated[dict[str, str] | None, _d('{path: TMDL text}, read instead of the model.')]
Start = Annotated[str, _d('Table the path starts at. Example: "order_items".')]
End = Annotated[str, _d('Table the path ends at. Example: "customers".')]
JoinRole = Annotated[str | None, _d('Your question\'s role: "ship to".')]
JoinTables = Annotated[list[str] | None, _d('More tables to reach with start and end: one join tree.')]   # GRAPH2a, KRUSGRAPH_JOIN_TREE=1 only
Check = Annotated[int, _d('How many top candidates are counted against the data. Default 15. Example: 5.')]
SourceName = Annotated[str | None, _d('Name of the dbt source. Default: the schema name. Example: "shop".')]
ArgumentsBlock = Annotated[bool, _d('true (default) puts test arguments under arguments: (dbt 1.10.5+); false writes '
                                    'them top-level for older dbt. Example: false.')]
DbtProject = Annotated[bool, _d('true: a whole dbt project as files (staging, marts per domain) instead of the sources file. '
                                 'Default false. Example: true.')]
Quality = Annotated[str | None, _d('Also drafts the same key and relationship checks as a Great Expectations suite per table '
                                   '("gx"), as SodaCL checks ("soda") or both ("both"), each with its rule and counts. Default none.')]
DbtProfile = Annotated[bool, _d('With project=true: adds a profiles.yml for Fabric with placeholders and no secret. Default false.')]
DriftApi = Annotated[str, _d('Existing API for GraphQL item to compare with, by name or id. Example: "shop_api".')]
DriftWritable = Annotated[bool, _d('Whether the update create_backend would make includes mutations, as its writable. '
                                   'Default false. Example: true.')]
AgentName = Annotated[str, _name("data agent", "shop_agent")]
Publish = Annotated[bool, _d('true (default) publishes the agent after creating or updating it; false leaves a draft. '
                             'Example: false.')]
AgentTests = Annotated[bool, _d('true also checks the plan against the rows (counts only, as validate_plan) and drafts 10-20 '
                                'test questions for the agent, each with the T-SQL that gives the right answer, the answer\'s '
                                'shape and the finding it tests. Default false.')]
SilverName = Annotated[str, _name("notebook item", "silver_shop")]
GoldName = Annotated[str, _name("notebook item", "gold_shop")]
MonitorDraftName = Annotated[str, _d('Base name of the notebook and pipeline. Default "" (drift_monitor_<schema>). '
                                     'Example: "drift_shop".')]
MonitorName = Annotated[str, _d('Base name of the notebook and pipeline; existing items with these names are updated '
                                'in place. Example: "drift_shop".')]
AlertEmail = Annotated[str, _d('Who gets changes; default you, "off" none.')]
AlertConnection = Annotated[str | None, _d('Office 365 Outlook connection id. Default: choose it on the activity.')]
HealthModel = Annotated[bool, _d('true builds the health model and report instead of the monitor: a Direct Lake semantic '
                                 'model <name>_health and a one-page report <name>_health_report on the lakehouse\'s '
                                 'krusgraph.health table, for one data product. Default false.')]
HealthProduct = Annotated[str, _d('With health_model: the data product\'s name for titles. Default "" (the schema).')]
HealthPlanId = Annotated[str, _d('With health_model: the data product\'s plan id, plan-<hex> (create_pipeline\'s '
                                 'health.plan_id). Default "": the plan of source and schema.')]
PipelineName = Annotated[str, _d('Display name of the pipeline; its check notebook is <name>_check. Existing items with '
                                 'these names are updated in place. Example: "pipeline_shop".')]
PipelineSilverName = Annotated[str, _d('Display name of the silver notebook the pipeline runs, updated in place if it exists. '
                                       'Default "" (silver_<schema>). Example: "silver_shop".')]
PipelineGoldName = Annotated[str, _d('Display name of the gold views notebook the pipeline runs, updated in place if it '
                                     'exists. Default "" (gold_<schema>). Example: "gold_shop".')]
Schedule = Annotated[bool, _d('false (default) creates the items without a schedule: a schedule needs '
                              'DataPipeline.Execute.All, opt-in on the hosted app (pipeline_execute); true adds the daily '
                              'schedule where that permission is granted. Example: true.')]
RunOnce = Annotated[bool, _d('true starts one run of the pipeline after it is created and reads it for up to two minutes '
                             '(per step: Succeeded, Failed or Running, with durations and a link). Default false: nothing '
                             'runs. Only after a dry run and the person\'s confirmation (confirm_jobs). Needs DataPipeline.Execute.All, opt-in.')]
PipelineSchedule = Annotated[dict | None, _d(
    'A schedule for the pipeline. Default none: nothing is scheduled. {"every": "day", "at": "06:00"} or {"every": '
    '"hours", "hours": 4, "at": "06:00"}, optional "time_zone" (default "Europe/Stockholm") and "start" (YYYY-MM-DD, '
    'default tomorrow). A schedule Krusgraph made is updated, others are left alone. Only after a dry run and the '
    'person\'s confirmation (confirm_jobs). Needs DataPipeline.Execute.All, opt-in.')]
ConfirmJobs = Annotated[str, _d(
    'The code the dry run gives in jobs.confirm, passed back only after the person has seen what runs and when and said '
    'yes. Required with dry_run=false when run_once or schedule is set; nothing runs or is scheduled without it.')]
AgentOntology = Annotated[str, _d('An ontology item of the workspace, name or id, to add as another data source of '
                                  'the agent (an ontology as a data agent source is a Fabric preview). Default "": none. '
                                  'Example: "shop_ontology".')]
# IGF1 (ignite.py): listed only with KRUSGRAPH_IGNITE on; off, they are left out of tools/list and ignored.
# PERM1: refresh_metadata is never listed (ignite.HIDDEN); plan_backend and validate_plan accept it as an alias of
# sync_sql_endpoint=true, so that a caller that still sends it does not break.
RefreshMetadata = Annotated[bool, _d('Alias of sync_sql_endpoint. Default false.')]
# TBL1 (table_gap.py): always listed; the explicit sync, only when the call sets it
SyncSqlEndpoint = Annotated[bool, _d('true: sync the SQL endpoint first, when asked.')]
AgentSemanticModel = Annotated[str, _d('A semantic model of the workspace, name or id, or "built" for the one Krusgraph '
                                       'built from this source and schema, to add as another data source of the agent '
                                       '(the agent answers over it with DAX). Default "": none.')]
AgentLayer = Annotated[str, _d('Which tables the agent reads, one layer only: "source" (default, the source schema), '
                               '"silver" (the silver tables create_silver_notebook writes, else the source), "gold" (the '
                               'gold views, else the source). The plan\'s tables in the other layers are deselected.')]
ExportItems = Annotated[list[str] | None, _d(
    'Which creating tools to export: create_backend, create_semantic_model, create_views, create_silver_notebook, '
    'create_drift_monitor, create_gold_views; or "pipeline", a draft no tool creates (silver, gold, then a check), with '
    'the silver and gold notebooks; or "catalog", item descriptions and tags (alone: no files). Default: all creating '
    'tools. Example: ["create_backend", "pipeline"].')]
ExportNames = Annotated[dict[str, str] | None, _d(
    '{tool: display name} per exported item. Default: <source>_api, <source>_model, silver_<schema>, '
    'drift_monitor_<schema>, gold_<schema>, pipeline_<schema> (its check notebook: <name>_check). '
    'Example: {"create_backend": "shop_api"}.')]
StarterApi = Annotated[str, _d('API for GraphQL item created by create_backend, by name or id.')]
ReadinessApi = Annotated[str, _d('API for GraphQL item created by create_backend, by name or id. Default "".')]
ReadinessModel = Annotated[str, _d('Power BI semantic model, by name or id, instead of api. Default "".')]
LineageTable = Annotated[str | None, _d('One table to trace: the answer adds what a change to it reaches. Default: none. '
                                        'Example: "orders".')]
LineageFormat = Annotated[Literal["graph", "openlineage"], _d('"graph" (default) or "openlineage": one OpenLineage '
                                    'RunEvent per object, tables as datasets with column names and types, relationship '
                                    'rules and counts in a custom facet; no row values.')]
LineageRuns = Annotated[str | None, _d('A data pipeline or notebook in the workspace, by name or id: the answer is then its '
                                       'latest runs, each activity\'s status, Fabric\'s error text and a heuristic category '
                                       'with a next step, instead of the graph. Default: none. Example: "pipeline_shop".')]
Question = Annotated[str, _d('The question, in Swedish or English. Example: "total amount per customer last month".')]
QuestionTables = Annotated[list[str], _d('Tables the question is about, exact names. Example: ["orders", "customers"].')]
QuestionApi = Annotated[str | None, _d('API for GraphQL item over the source; when given, a GraphQL query is drafted too. '
                                       'Default: none (T-SQL only). Example: "shop_api".')]
Query = Annotated[str, _d('GraphQL query text; mutations and subscriptions are refused. Default "" (then question is '
                          'used). Example: "{ customers(first: 5) { items { customer_id name } } }".')]
Variables = Annotated[dict | None, _d('GraphQL variables for query. Default: none. Example: {"id": 42}.')]
GraphqlQuestion = Annotated[str | None, _d('Instead of query: a question in Swedish or English, built into a query as '
                                           'answer_query_draft does and run. Default: none. Example: "orders per '
                                           'customer".')]
GraphqlTables = Annotated[list[str] | None, _d('With question: the tables it is about. Default: none. Example: '
                                               '["orders", "customers"].')]
GraphqlSource = Annotated[str | None, _d('With question: the lakehouse or warehouse the API reads. Default: none. '
                                         'Example: "demo_lh".')]
SapSchema = Annotated[str, _d('Schema with the SAP tables, as the mirroring or pipeline named it. Default "dbo". Example: '
                              '"sap".')]
SapKeys = Annotated[dict[str, list[str]] | None, _d(
    'Key overrides as in plan_backend, {table: [columns]}; they win over the pack. Default none. Example: '
    '{"vbap": ["mandt", "vbeln", "posnr"]}.')]
SapConfirmed = Annotated[list[dict] | None, _d(
    'Confirmed relationships as in plan_backend; they win over the pack. Default none. Example: [{"source": "vbap", '
    '"source_cols": ["mandt", "vbeln"], "target": "vbak", "target_cols": ["mandt", "vbeln"]}].')]
SapVariant = Annotated[str | None, _d('"ecc" or "s4hana" to consider only that variant\'s tables. Default: the tables '
                                      'present decide. Example: "s4hana".')]
SapExport = Annotated[str, _d('"none" (default), or one export of the plan: "krusgraph" (keys/confirmed), "dab" (Data '
                              'API builder config), "extraction" (tables, keys, delta columns) or "dbt". Example: "dbt".')]



# ------------------------------------------------------------------ start (n219) ---------------------
# Short on purpose: the read-only listing has a size cap (tests/test_tool_descriptions.py).

StartPick = Annotated[str, _d('Chosen so far; "" if not yet.')]
StartStep = Annotated[str, _d('Step to show: data, check, decide, dry_run, create or done (the answer\'s after names it). '
                              '"latest" is the card\'s own read-only check.')]
if __import__("os").environ.get("KRUSGRAPH_OUTSIDE_FABRIC", "").strip().lower() in ("1", "true", "yes", "on"):
    # DBSTART1 (outside_fabric.py): the step's one more value; off, the parameter is as before
    StartStep = Annotated[str, _d('Step to show: data, check, decide, dry_run, create or done (the answer\'s after names it). '
                                  '"latest" is the card\'s own read-only check. "outside": data not in Fabric yet.')]
StartPlan = Annotated[dict | None, _d('{keys, confirmed, decisions} so far, as review_plan takes them.')]
StartCreate = Annotated[list[str] | None, _d('Step create: dry-run item names the user asked to create.')]
StartConfirm = Annotated[bool, _d('Step create: true only after the user said yes to exactly those names.')]
StartSample = Annotated[bool, _d('true: the synthetic shop sample; no Fabric.')]
# WB12 (#75): the start prompt's one argument, as the question the claude.ai prompt dialog shows
StartPromptSample = Annotated[str, _d('Use the synthetic shop sample? Type yes. Leave empty to use your own Fabric data.')]

# ------------------------------------------------------------------ publish_catalog (CA1) ---------------

CatalogItems = Annotated[list[str] | None, _d(
    'More item names to describe and tag, besides the source and the items Krusgraph built. Default none.')]
CatalogOwner = Annotated[str | None, _d('The data products\' owner, a person\'s name or e-mail. Default: not chosen yet.')]
CatalogConfirm = Annotated[str | None, _d('With dry_run=false: the confirm value the dry run returned.')]
CatalogCheckRows = Annotated[bool, _d('true (default): counts keys and orphans for the evidence line and the rules.')]

# ------------------------------------------------------------------ AP2: analysis_plan, analysis_notebook_draft -------
AnalysisProfile = Annotated[bool, _d('true (default) counts the rows (never a value); false: names only.')]
AnalysisWeights = Annotated[dict[str, float] | None, _d('Your value per analysis, e.g. {"A2": 5}; 0-5.')]
DocumentTypes = Annotated[dict[str, list[str]] | None, _d('Return/credit types, e.g. {"credit_billing_types": ["G2"]}.')]
AnalysisMaxItems = Annotated[int, _d('Cap on counting queries, 1-60. Default 20.')]
Analysis = Annotated[str, _d('A7 (forecasting), A8 (RFM) or A3 (ABC/XYZ).')]
OutputSchema = Annotated[str, _d('Schema the notebook writes its one result table to.')]
# RQ1: requirements_draft, a pasted requirements list (for example a Copilot Workspace summary) matched by rules
Requirements = Annotated[str, _d('Requirements, one per line (pasted). Up to 20.')]
RequirementsWorkspace = Annotated[str, _d('Workspace; empty with sample.')]
RequirementsSource = Annotated[str, _d('Source; empty with sample.')]
RequirementsValidate = Annotated[bool, _d('Count the joins used.')]
RequirementsSample = Annotated[bool, _d('true: synthetic SAP demo, offline.')]
RequirementsSourcePlan = Annotated[bool, _d('true: add the source plan.')]
AgentRequirements = Annotated[str | None, _d('Requirements list; answerable ones become example queries.')]
# BL64: semantic_view_draft, the plan as Fabric semantic view YAML
ViewDraftName = Annotated[str, _d('View and folder name.')]
ViewValidate = Annotated[bool, _d('Count keys and links.')]
ViewSilver = Annotated[bool, _d('true: silver\'s combined keys.')]
# LFD5: propose_change, with KRUSGRAPH_CHANGES=1 only (docs/CHANGES.md). Short: it is listed by default when on.
Change = Annotated[dict, _d('One change (docs/CHANGES.md). Example: {"type": "filter_rows", "table": "customers"}.')]
AppliedChanges = Annotated[list[dict] | None, _d('Changes applied so far, in order. Default none.')]
# LFD6: apply_change, with KRUSGRAPH_CHANGES=1 only.
ChangeConfirm = Annotated[str, _d('With dry_run=false: the confirm (upd-…) propose_change returned.')]
# GR1: match_records, the same records in two or three systems, counted on the rows
MatchSides = Annotated[list[dict] | None, _d(
    '2-3 sides: {source, schema, table, key, compare?: {field: column}, rules?}. Rules N1-N4; default by name. '
    'Example: [{"source": "crm_lh", "schema": "crm", "table": "accounts", "key": "org_no", "compare": {"name": '
    '"account_name"}}, ...]. Default with sample: CRM, ERP, MDM.')]
MatchWorkspace = Annotated[str, _d('Workspace; empty with sample.')]
MatchEntity = Annotated[str, _d('What a row is. Default "customer".')]
MatchSample = Annotated[bool, _d('true: synthetic CRM, ERP, MDM; no Fabric.')]
# SW2: cost_sweep, who reads a SQL endpoint (Query Insights); SW3: empty for the workspace pass
SweepSource = Annotated[str, _d('Lakehouse or warehouse, name or id; empty: the whole workspace.')]
SweepDays = Annotated[int, _d('Days back, 1-30.')]
# SW5: sweep_apply, with KRUSGRAPH_SWEEP_APPLY=1 only
SweepSwitchOff = Annotated[list[str] | None, _d('Ids from cost_sweep: "<item id>/<schedule id>" or "<model id>/refresh".')]
SweepSwitchOn = Annotated[list[dict] | None, _d('Receipts of earlier switch-offs, as given, to switch back on.')]
SweepConfirmed = Annotated[list[str] | None, _d('With dry_run=false: the confirm code of each item the person said yes to.')]

# ------------------------------------------------------------------ SCAN2: analyze_repo, repo_hints ---------------------
# Listed only with KRUSGRAPH_REPO_HINTS=1 (repo_hints.on); off, tools/list is as before SCAN2.
RepoHints = Annotated[dict | None, _d('The hints analyze_repo answered: keys and links the repo declares, '
                                      'rule "repo declaration". Default none.')]
RepoFiles = Annotated[dict[str, str] | None, _d('Repository files as {path: text}: dbt YAML, dbt_project.yml, TMDL. '
                                                'profiles.yml, .env, seeds/, target/ are refused unread.')]
RepoWorkspace = Annotated[str | None, _d('Fabric workspace, to match the names to a source. Default none.')]
RepoSource = Annotated[str | None, _d('Lakehouse, warehouse or SQL database whose tables the names are matched to.')]
RepoSchema = Annotated[str | None, _d('Schema of the source. Default "dbo" when a source is given.')]
# MIGHOST1: migration_plan and migration_compare, with KRUSGRAPH_MIGRATION_TOOLS=1 only (docs/MIGRATE-DATABRICKS-SNOWFLAKE.md)
MigExport = Annotated[dict, _d(
    'The export as {file name: CSV text}: tables.csv, columns.csv and the key files. Up to 2 MiB.')]
MigSourceSystem = Annotated[Literal["snowflake", "databricks"], _d('Where the export is from.')]
if __import__("os").environ.get("KRUSGRAPH_DB_EXPORT", "").strip().lower() in ("1", "true", "yes", "on"):
    # DBEXP1 (migrate/dbexport.py): a SQL Server or PostgreSQL export too; off, the parameter is as before
    MigSourceSystem = Annotated[Literal["snowflake", "databricks", "sqlserver", "postgres"], _d('Where the export is from.')]
MigSourceSchema = Annotated[str | None, _d('Schema in the export. Default: its single schema.')]
MigTarget = Annotated[Literal["lakehouse", "warehouse"], _d('Fabric target. Default "lakehouse".')]
MigDetail = Annotated[Literal["summary", "full"], _d('"full" adds T-SQL drafts and counting SQL.')]
MigBefore = Annotated[str, _d('migration_plan\'s source_sql result, CSV metric,value. Up to 512 KiB.')]
MigSchema = Annotated[str, _d('Schema the tables landed in. Default "dbo".')]
MigReport = Annotated[dict | None, _d('The migration report instead: {} or {date, decisions, compare, build}.')]
# SRC2: ingest_plan_draft, with KRUSGRAPH_INGEST_PLAN=1 only (docs/INGEST-PLAN.md)
IngestNeed = Annotated[str, _d('The need in a sentence or a list. Example: "revenue per customer from Fortnox and HubSpot".')]
IngestSystems = Annotated[list[str] | None, _d('Systems, by name or card id. Default: the ones the need names.')]
IngestHas = Annotated[list[str] | None, _d(
    'What the customer has, from a fixed list (docs/INGEST-PLAN.md), e.g. ["sap_datasphere", "bc_on_premises"]; '
    '"<card>:<word>" for one system. Default none.')]
IngestLanded = Annotated[list[str] | None, _d('Systems already in the workspace (rule I1). Default none.')]
