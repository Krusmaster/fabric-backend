<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/monitor.md: edit that file -->
# Monitor ERP

Monitor ERP is a Swedish ERP for manufacturing companies. Krusgraph has no card and no pack for it, so everything here rests on the
general rules and on what lands. The first question is which database engine your installation runs on, because that decides
which ways into Fabric exist.

**Kind:** Business systems. **Keys:** None known: inferred from the names and the rows. **Switch:** None: no card, no pack.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/monitor](https://krusgraph.com/docs/systems/monitor).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Monitor ERP"] --> P["A file export, or a notebook or tool over the API"]
  P --> L["OneLake: tables in a lakehouse, named by whoever loads them"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Monitor ERP is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **The database engine is SQL Anywhere or PostgreSQL**, by installation, says a third party's package. SQL Anywhere is not on
  [the mirroring list](https://learn.microsoft.com/en-us/fabric/mirroring/overview). PostgreSQL is, but only from Azure Database for PostgreSQL
  flexible server, not from a server of your own.
- **Copy job or Dataflow Gen2** read [PostgreSQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) through a gateway, if direct reads are allowed. The
  overview also lists Sybase and ODBC; whether either reads SQL Anywhere was not read.
- **A notebook or tool over the API**: designed, not built, in Krusgraph.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to Krusgraph's file path.

## Keys to expect

None can be promised. A third party's package gives these names, second hand:

- The customer: `Id`, `Code` (the customer number) and `Name`.
- The order: `CustomerId`, `OrderNumber`, `OrderDate`.
- The invoice: `CustomerId`, `InvoiceNumber`, `InvoiceDate`, `DueDate`.

## What Krusgraph knows

No card and no pack: the general rules read the names and the rows, and `validate_plan` counts what they propose. What it would
take to build a pack, and what we would ask the vendor, is on [Monitor ERP and
Krusgraph](https://krusgraph.com/docs/concepts/monitor-erp-and-krusgraph).

## Traps

These follow from the third party's names, so look for them in your own tables:

- **`Id` and `Code` are two numbers.** Orders point at `Id`; people and other systems use `Code`. A match with a CRM has to use
  `Code`.
- **The company is in the API's address, not in the rows.** With two companies in one lakehouse, add a company column when you
  land them, or the same customer number is two customers.
- **One session per user**, says the package. A load that signs in as a person can sign that person out: use a user of its own.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What it can carry depends on the tables you land.

With other systems: a customer table of your own can be a side in the match by [the names it
has](../SWITCHES.md), with `KRUSGRAPH_OWN_MASTERS`.

## A first step

These are invented tables with the third party's column names, not Monitor's own tables. Order 5003 is for a customer who was not
landed. Save the three files:

`data/Customer.csv`:

```csv data/Customer.csv
Id,Code,Name
9001,100,Alpha AB
9002,101,Bravo AB
```

`data/CustomerOrder.csv`:

```csv data/CustomerOrder.csv
Id,OrderNumber,CustomerId,OrderDate
1,5001,9001,2026-11-02
2,5002,9002,2026-11-03
3,5003,9009,2026-11-03
```

`data/Invoice.csv`:

```csv data/Invoice.csv
Id,InvoiceNumber,CustomerId,InvoiceDate
1,7001,9001,2026-11-20
2,7002,9002,2026-11-21
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
NEEDS A LOOK: 3 of 3 keys unique, 1 of 2 relationships hold without orphans
  key Customer(Id): unique in all 2 rows
  key CustomerOrder(Id): unique in all 3 rows
  key Invoice(Id): unique in all 2 rows
  CustomerOrder.CustomerId -> Customer: 1 of 3 rows (33.3%) point at nothing
  Invoice.CustomerId -> Customer: holds for all 2 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

The general rules find both links to `Id`, and the count finds the order without a customer. Nothing says that `Code` is the number
your CRM knows: that is for you to say.

## Not read, not tried

- The vendor's own documentation, its terms for the API, and whether direct reads of the database are allowed: [the open
  questions](../NORDIC-PACK.md#open-vendor-questions).
- The package with the names says itself that some addresses can differ in your version.
- Not yet tried live: no Monitor database, API or export has been read.

## Sources

- Third parties' packages on npm, read 28 December 2026: [monitor-erp-mcp](https://www.npmjs.com/package/monitor-erp-mcp) 0.1.0 (no licence given; the names) and
  [@monitor-china/monitor-erp-db-mcp-server](https://www.npmjs.com/package/@monitor-china/monitor-erp-db-mcp-server) 1.0.0 (ISC; the two engines).
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
  Also [the mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview), and [PostgreSQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview), read 27 December 2026.
- In the repository: [the plan for Monitor customers](../NORDIC-PACK.md#monitor-erp-customers).
- Krusgraph is independent and not affiliated with Monitor ERP System AB.
