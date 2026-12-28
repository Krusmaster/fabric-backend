# Monitor ERP

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** ERP. **Keys:** none known: inferred from the names and the rows. **Switch:** none (no card, no pack).

**In depth:** [Monitor ERP and Krusgraph](https://krusgraph.com/docs/concepts/monitor-erp-and-krusgraph), [the plan for Monitor customers](../NORDIC-PACK.md#monitor-erp-customers).

## What Krusgraph knows

No card and no pack. The two pages above say what would be needed to build one, how the data can reach Fabric, and which questions the vendor has to answer. This page adds what was read on 28 December 2026 and what to look at first.

### What third parties' open packages say

| | Read | Second hand from |
|---|---|---|
| The database | SQL Anywhere or PostgreSQL, by installation | [@monitor-china/monitor-erp-db-mcp-server](https://www.npmjs.com/package/@monitor-china/monitor-erp-db-mcp-server) 1.0.0 (ISC) |
| The API | one address per language and company, a session after sign-in, OData-style filters | [monitor-erp-mcp](https://www.npmjs.com/package/monitor-erp-mcp) 0.1.0 (no licence given) |
| Customer | `Id`, `Code` (the customer number), `Name` | the same |
| Order | `CustomerId`, `OrderNumber`, `OrderDate` | the same |
| Invoice | `CustomerId`, `InvoiceNumber`, `InvoiceDate`, `DueDate` | the same |

The second package says itself that some addresses follow a common convention and can differ in your version. Nothing here is a source for a pack.

### What follows for Fabric

- **The engine decides the way in.** SQL Anywhere is not on Fabric's mirroring list. PostgreSQL is, but from Azure Database for PostgreSQL flexible server, not from a server of your own. So ask first: which engine, and where does it run?
- **`Id` and `Code` are two numbers.** Orders point at `Id`; people, invoices and other systems use `Code`. A match with a CRM has to use `Code`.
- **The company is in the address, not in the rows.** With two companies in one lakehouse, add a company column when you land them, or the same customer number is two customers.
- **One session per user**, says the package: a load that signs in with a person's user can sign that person out. Use a user of its own.

### An example

None. An example needs table names from a source that can be named, and there is none yet. The general rules run on whatever lands, and [the ERP in Swedish names](../NORDIC-PACK.md) shows what they find on a made-up one.

### Not read and not tried

- The vendor's own documentation, its terms for the API and whether direct reads of the database are allowed. The questions are listed in [NORDIC-PACK.md](../NORDIC-PACK.md#open-vendor-questions).
- No Monitor database, API or export has been read. Not yet tried live.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Monitor ERP is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Mirroring | SQL Anywhere is not on the list; PostgreSQL only from Azure Database for PostgreSQL flexible server | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/mirroring/overview) | L | 28 Dec 2026 |
| Dataflow Gen2 or pipeline for SQL Anywhere | the connector overview lists Sybase and ODBC; whether either reads SQL Anywhere is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| Copy job or Dataflow Gen2 from PostgreSQL | where the installation runs on PostgreSQL and direct reads are allowed; through a gateway | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) | L | 27 Dec 2026 (round DBPATH1) |
| A notebook or tool over the API | designed, not built, in Krusgraph | [CONNECT-DESIGN.md](../CONNECT-DESIGN.md) | repo | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- By the names that land: a customer table of your own can be matched with `KRUSGRAPH_OWN_MASTERS` ([SWITCHES.md](../SWITCHES.md))

## Flow sketch

```mermaid
flowchart LR
  S["Monitor ERP"] --> P["File export, or a notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
