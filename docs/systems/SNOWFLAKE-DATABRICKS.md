# Snowflake, Azure Databricks

Written 27 December 2026 by round SYSDOC1. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor.

**Category:** data platform. **Keys:** Declared keys where the platform has them; mirroring brings none. **Switch:** `KRUSGRAPH_MIGRATION_TOOLS` (hosted migration tools).

**In depth:** [Move to Fabric](../MIGRATE-DATABRICKS-SNOWFLAKE.md), [Snowflake](../SNOWFLAKE.md), [Databricks](../DATABRICKS.md).

## What Krusgraph knows

Plans the tables once they are mirrored into Fabric; the local server's adapters (Draft only) read their declared keys. The move to Fabric is described in [MIGRATE-DATABRICKS-SNOWFLAKE.md](../MIGRATE-DATABRICKS-SNOWFLAKE.md), with the migration's own flow sketch in [The flow at a glance](../MIGRATE-DATABRICKS-SNOWFLAKE.md#the-flow-at-a-glance-migflow1); the sketch below is only the path of tables already mirrored.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Mirroring for Snowflake | database or metadata mirroring | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 27 Dec 2026 |
| Mirrored Azure Databricks catalog | metadata mirroring: the catalog structure, the data through shortcuts | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 27 Dec 2026 |
| Copy job or pipeline | Snowflake as source and target; Azure Databricks in pipelines | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 27 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- The migration plan and report, and `migration_compare`'s before and after counts, behind `KRUSGRAPH_MIGRATION_TOOLS` ([MIGRATE-DATABRICKS-SNOWFLAKE.md](../MIGRATE-DATABRICKS-SNOWFLAKE.md))

## Flow sketch

```mermaid
flowchart LR
  S["Snowflake, Azure Databricks"] --> P["Mirroring"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
