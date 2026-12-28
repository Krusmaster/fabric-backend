<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/postgresql.md: edit that file -->
# PostgreSQL (a line-of-business database)

For PostgreSQL the first question is where it runs. Fabric mirrors one kind, Azure Database for PostgreSQL flexible server; on
your own server or in another cloud the way in is a Copy job.

**Kind:** Databases. **Keys:** The declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/postgresql](https://krusgraph.com/docs/systems/postgresql).

## From the system to Fabric items

```mermaid
flowchart LR
  S["PostgreSQL (a line-of-business database)"] --> P["Mirroring from Azure's flexible server, or a Copy job"]
  P --> L["OneLake: a mirrored database, or tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Mirroring** (rule I4) from Azure Database for PostgreSQL flexible server, General Purpose or Memory Optimized; the
  Burstable tier is not taken: [Learn](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql).
- **Its limits**: versions 14 to 18, at most 1,000 tables, no views, foreign tables, partitioned tables or TimescaleDB
  hypertables, and the role has to own the tables: [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations).
- **Tables without a primary key**: a unique index on columns that are NOT NULL, or REPLICA IDENTITY FULL with more load on
  the source: [Learn, troubleshooting](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-troubleshoot).
- **Copy job** (I5): full load, or incremental by a watermark column. PostgreSQL is not in its change data capture table:
  [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors).
- **Dataflow Gen2 and pipelines**, with or without a gateway: [Learn, the PostgreSQL
  connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview).
- **No shortcut** points at a PostgreSQL database: [Learn, shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).

## Keys to expect

Whatever the database declares: PostgreSQL schemas often have primary and foreign keys, and `customer_id` in one table is
`customer_id` in the next. After landing Krusgraph reads those names and counts the rows. A line table is usually keyed by its
parent and a number, such as `sales_order_id` + `line_no`.

## What Krusgraph knows

Behind `KRUSGRAPH_DB_EXPORT`:

- **A generic source card**: the routes and limits above, with no list of tables.
- **An export and a count before the move**: two read-only scripts for your administrator. The first writes tables, columns and
  declared keys and links to a file; the second counts whether they hold. The plan then says, table by table, whether
  mirroring takes it. [How the scripts work](../DB-EXPORT.md).

## Traps

- **`NOT VALID` means not checked.** A foreign key added that way can be broken by rows that were already there. Count it.
- **`numeric` without a precision.** A value with more than 38 digits becomes NULL in the mirrored database, without an error.
- **Two pages, two answers.** Learn's limits page lists json, xml, interval, network, range and geometric columns as not mirrored,
  and its troubleshooting page lists most of them as handled. Krusgraph goes by the stricter page. Try one table first.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. With other systems: a table that matches a known
system's names is read as that system's. With `KRUSGRAPH_OWN_MASTERS`, a database with one customer, product or supplier table by
name joins the match.

## A first step

Ask for an ingest plan and say where the database runs. An operator turns on `KRUSGRAPH_INGEST_PLAN` for the tool and
`KRUSGRAPH_DB_EXPORT` for the card; then `ingest_plan_draft` takes:

```json ingest_plan_draft
{"need": "revenue per customer", "systems": ["PostgreSQL"], "has": ["postgresql:postgres_azure"]}
```

Its answer, cut to the route and the questions:

```text
PostgreSQL (a line-of-business database): route I4, Mirroring from Azure Database for PostgreSQL flexible server (14 to 18, not the Burstable tier)
  question: Which tables does the need read? A database has no fixed object list: name them, or land the schema and let plan_backend read it.
```

Without the `has`, the route is a Copy job, and where it runs is the first question. For the tables, save this as `columns.csv`:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
customer,customer_id,int
customer,name,text
sales_order,sales_order_id,int
sales_order,customer_id,int
sales_order,ordered_at,timestamp
order_line,sales_order_id,int
order_line,line_no,int
order_line,product_id,int
product,product_id,int
product,sku,text
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (4 tables) (schema dbo, 4 tables)
4 tables, 4 with keys, 3 relationships
  key customer(customer_id)  [K2]
  key sales_order(sales_order_id)  [K2]
  key product(product_id)  [K2]
  key order_line(sales_order_id, line_no)  [K5]
  sales_order.customer_id -> customer.customer_id  [R1]
  order_line.sales_order_id -> sales_order.sales_order_id  [R1]
  order_line.product_id -> product.product_id  [R1]
next: krusgraph plan with the same source checks these against the rows
```

## Not read, not tried

- The two scripts were run on PostgreSQL 16.16 on a local test server with invented data. No other version and no managed
  service has been tried.
- Not yet tried live: no landing in Fabric from PostgreSQL has been run by Krusgraph.

## Sources

- Microsoft Learn, read 27 December 2026: [mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql), [its
  limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-limitations), [troubleshooting](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-postgresql-troubleshoot),
  [Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors), [the PostgreSQL
  connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview) and [shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).
- In the repository: [data that is not in Fabric yet](../NOT-IN-FABRIC-YET.md), [the export and the count](../DB-EXPORT.md).
- Krusgraph is independent and not affiliated with the PostgreSQL project or Microsoft.
