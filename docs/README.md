# The documentation in this folder: where to start

Round DOCTRUE1, 27 December 2026. For anyone who opens this folder and wants the right page. The reader's guide to the
product is on the site, https://krusgraph.com/docs; the pages here go deeper, and many of them are records of how a
part was built.

**How to read a page's date.** The pages listed below are meant to follow the code; tell us where one does not. Every other page here is a
design, a test record or a round's note: it says what was true on the date near its top, and later rounds may have
changed it. What has run in Fabric, and what has not, is in [LIVE-TEST.md](LIVE-TEST.md); what changed is in the
[changelog](../CHANGELOG.md).

## Use it

- [GETTING-STARTED.md](GETTING-STARTED.md): what Krusgraph reads and what your administrator turns on.
- [NOT-IN-FABRIC-YET.md](NOT-IN-FABRIC-YET.md): when your data is still in a database somewhere else (behind a switch).
- [START-KRUSGRAPH.md](START-KRUSGRAPH.md): the guided path in the chat, step by step.
- [LOCAL.md](LOCAL.md): the server on your own machine, against SQL Server or files.
- [CLI.md](CLI.md): the command line `krusgraph`.
- [Krusgraph in your own notebook](USE-IN-A-NOTEBOOK.md#1-choose-the-notebook): which notebook
  can install it, then reading, counting and drafting step by step.
- [TOOL-ERRORS.md](TOOL-ERRORS.md): what each error `kind` means and what fixes it.
- [RULE-NAMES.md](RULE-NAMES.md): what a code such as K2, M1 or P4 stands for.

## Know what it knows

- [SYSTEMS.md](SYSTEMS.md): each source system, with a page of its own per system.
- [PACKS.md](PACKS.md): the knowledge packs: [SAP](SAP.md), [Salesforce](SALESFORCE.md), [Dynamics 365](DYNAMICS365.md),
  [Younium beside Salesforce](YOUNIUM-SALESFORCE.md). For Nordic systems: [NORDIC-PACK.md](NORDIC-PACK.md).
- [INFERENCE.md](INFERENCE.md): how keys and links are found, measured on public schemas.
- [MULTI-SOURCE.md](MULTI-SOURCE.md) and [MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md): links across schemas and systems.
- [EXAMPLE-ONE-COMPANY.md](EXAMPLE-ONE-COMPANY.md): one invented company from seven sources to checked numbers.
- [DB-EXPORT.md](DB-EXPORT.md): the scripts a database administrator runs before a move, and what they read.
- [COLUMN-TRACE.md](COLUMN-TRACE.md): the page that traces a column in SQL files and notebooks back to its source.
- [CHECK-POSTGRES.md](CHECK-POSTGRES.md): the check for Supabase and PostgreSQL without Fabric.
- [CHECK-SOURCES.md](CHECK-SOURCES.md): the check for Snowflake, Databricks, MySQL and MariaDB without Fabric.
- [PLATFORMS.md](PLATFORMS.md): Fabric, SQL Server, [Databricks](DATABRICKS.md), [Snowflake](SNOWFLAKE.md).

## Build and keep it running

- [NOTEBOOKS.md](NOTEBOOKS.md), [DBT.md](DBT.md), [SEMANTIC-VIEWS.md](SEMANTIC-VIEWS.md), [OSSIE.md](OSSIE.md) and
  [DATA-CONTRACT.md](DATA-CONTRACT.md): what is written from a plan. Which way fits a team:
  [CHOOSE-DBT-OR-NOTEBOOKS.md](CHOOSE-DBT-OR-NOTEBOOKS.md).
- [DIRECT-LAKE.md](DIRECT-LAKE.md) and [DIRECT-LAKE-MOVE.md](DIRECT-LAKE-MOVE.md): whether a semantic model runs in
  Direct Lake, and what stops an Import model from moving.
- [LAKEHOUSE-SCHEMAS.md](LAKEHOUSE-SCHEMAS.md): lakehouses with and without schemas.
- [HEALTH.md](HEALTH.md), [SCHEDULES.md](SCHEDULES.md) and [OPERATIONS-KEEP-FRESH.md](OPERATIONS-KEEP-FRESH.md): checks
  and refreshes after the build.
- [SECURITY-ROLES.md](SECURITY-ROLES.md) and [WORKSPACE-ACCESS.md](WORKSPACE-ACCESS.md): row-level security and workspace
  roles, as drafts.

## Host it and trust it

- [SELF-HOSTING.md](SELF-HOSTING.md): Krusgraph in your own Azure tenant.
- [OPERATIONS.md](OPERATIONS.md): limits, logs and every operator switch.
- [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md): the maintainer's steps to release a version.
- [SCOPES.md](SCOPES.md): the permissions each tool uses.
- [TRUST.md](TRUST.md), [SECURITY.md](SECURITY.md) and [LICENSING.md](LICENSING.md).

## Work on the code

- [ARCHITECTURE.md](ARCHITECTURE.md): the engine and the platform adapters.
- [The APIs Krusgraph calls in Fabric](ARCHITECTURE.md#the-apis-krusgraph-calls-in-fabric): each call, when it runs, its permission and its switch.
- [SITE.md](SITE.md) and [BLOG.md](BLOG.md): the website.
- [WORKLOAD-DEV.md](WORKLOAD-DEV.md): the item inside Fabric.
- The rules for a change: [CONTRIBUTING.md](../CONTRIBUTING.md).
