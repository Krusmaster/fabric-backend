# SQL Server (a line-of-business database)

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** database. **Keys:** Declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT` (the export and the count before the move; the card needs none).

**In depth:** [Source cards](../INGEST-PLAN.md#the-source-cards), [My data is not in Fabric yet](../NOT-IN-FABRIC-YET.md).

## What Krusgraph knows

A generic source card: no fixed object list. Name the tables, or land the schema and let `plan_backend` read the declared keys (K0, R0) and the names.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring for SQL Server (I4) | 2016 to 2022 with change data capture; 2025 through Azure Arc; a gateway behind a firewall | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) | L | 27 Dec 2026 |
| Mirroring for Azure SQL Database | vCore tiers; not DTU Free, Basic or Standard under 100 DTU; a table without a primary key too, since April 2025; not with change data capture or Azure Synapse Link on | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-database-limitations) | L | 27 Dec 2026 |
| Mirroring for Azure SQL Managed Instance | depends on the instance's update policy: on SQL Server 2022 it uses change data capture and needs a primary key | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/azure-sql-managed-instance-limitations) | L | 27 Dec 2026 |
| Copy job or pipeline (I5) | SQL Server database as source and target | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |
| Metadata export (DBEXP1, behind `KRUSGRAPH_DB_EXPORT`) | a read-only script the database administrator runs; Krusgraph plans the move from its one JSON file without connecting | [DB-EXPORT.md](../DB-EXPORT.md) | repo | 27 Dec 2026 |
| Count before the move (DBPATH1, behind `KRUSGRAPH_DB_EXPORT`) | a counting script in small parts, whole numbers only; run on SQL Server 2022 with synthetic data only | [DB-EXPORT.md](../DB-EXPORT.md#10-count-before-the-move-dbpath1) | repo | 27 Dec 2026 |
| Dataflow Gen2 | the SQL Server database connector | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- Whatever the landed tables hold: a table that matches a known master's names is read as that master

## Flow sketch

```mermaid
flowchart LR
  S["SQL Server (a line-of-business database)"] --> P["Mirroring, or Copy job"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
