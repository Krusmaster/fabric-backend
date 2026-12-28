<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/business-central.md: edit that file -->
# Dynamics 365 Business Central

Business Central keeps every company's customers, items and orders apart, and the same number exists in each of them. The
company is therefore part of every key, and the first thing to check after the tables have landed is that it came along.

**Kind:** Business systems. **Keys:** the company + `No.`; the company + `Document Type` + `No.` for sales and purchase headers. **Switch:** `KRUSGRAPH_CARD_MASTERS` (its orders in the match).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/business-central](https://krusgraph.com/docs/systems/business-central).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Dynamics 365 Business Central"] --> P["Its own mirroring, or Dataflow Gen2"]
  P --> L["OneLake: an open mirrored database, or tables in a lakehouse"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Its own mirroring** (rule I3), for Business Central online from version 29.1: an extension mirrors the tables you select
  to an open mirrored database, up to 1,000 tables over several companies. Learn calls it a production-ready preview:
  [Learn, Business Central in Fabric](https://learn.microsoft.com/en-us/dynamics365/business-central/admin-fabric).
- **Mirroring for SQL Server** (I4), for Business Central on premises: its own database, with change data capture, through a
  gateway: [Learn](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server).
- **Dataflow Gen2** (I6) has a Business Central connector; Copy job does not: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview). It reads the
  API's entities (`salesOrders`, `customers`), which are keyed by a GUID and not by `No.`, so the pack does not describe
  them.
- **An older export.** The table names of the archived bc2adls export are read too.

## Keys to expect

- Customer, vendor and item: the company + `No.`.
- Sales and purchase header: the company + `Document Type` + `No.`. The line adds `Line No.`.
- Posted sales invoice: the company + `No.`. Ledger entries: the company + `Entry No.`.
- The company is a column (`$Company`) in an export, and part of the table's name in the SQL database.

## What Krusgraph knows

The Business Central part of the Dynamics 365 pack: 17 tables with their keys and 28 links, no switch needed. It reads the
spellings of the SQL database (`Sales_Header`, `No_`) and of bc2adls (`SalesHeader-36`). [The Dynamics 365 source
page](https://krusgraph.com/sources/dynamics365) lists the tables.

## Traps

- **The header has no amount.** `Amount` on a sales header or a customer ledger entry is computed when it is read (a FlowField)
  and is not stored, so it does not come with the tables. Sum the lines, or the detailed ledger entries.
- **Sales Header is not only orders.** Quotes, orders, invoices and credit memos share the table. A sum without a filter on
  `Document Type` adds quotes to orders, and adds credit memos instead of taking them away.
- **`No.` on a line is not always an item.** It is an item only when `Type` is Item (2); otherwise a ledger account, a resource
  or something else.
- **One sale is written many times.** Posting an invoice writes invoice lines, a customer ledger entry, ledger entries and
  value entries. Take revenue from one of them.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: sales orders, posted
invoices, receivables, purchase orders, stock movements and the general ledger.

With other systems, once a person has accepted the customer links:

- **One customer.** `Customer` is matched with the customers of your other systems, for example the accounts in Dynamics 365
  Sales.
- **Customer 360 and Quote to cash**, behind `KRUSGRAPH_CROSS_PRODUCTS`: posted invoices are the invoiced side. Its orders
  join with `KRUSGRAPH_CARD_MASTERS`.
- **Products and suppliers**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `Item` and `Vendor`.

## A first step

Save this as `columns.csv`: a few column names in the SQL database's spelling, no rows. The same list for your own tables
comes from `INFORMATION_SCHEMA.COLUMNS`.

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
Customer,COMPANY,nvarchar
Customer,No_,nvarchar
Customer,Name,nvarchar
Sales_Header,COMPANY,nvarchar
Sales_Header,Document_Type,int
Sales_Header,No_,nvarchar
Sales_Header,Sell_to_Customer_No_,nvarchar
Sales_Line,COMPANY,nvarchar
Sales_Line,Document_Type,int
Sales_Line,Document_No_,nvarchar
Sales_Line,Line_No_,int
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (3 tables) (schema dbo, 3 tables)
3 tables, 3 with keys, 2 relationships
  key Customer(COMPANY, No_)  [Dynamics 365 pack]
  key Sales_Header(COMPANY, Document_Type, No_)  [Dynamics 365 pack]
  key Sales_Line(COMPANY, Document_Type, Document_No_, Line_No_)  [Dynamics 365 pack]
  Sales_Header.COMPANY+Sell_to_Customer_No_ -> Customer.COMPANY+No_  [Dynamics 365 pack]
  Sales_Line.COMPANY+Document_Type+Document_No_ -> Sales_Header.COMPANY+Document_Type+No_  [Dynamics 365 pack]
next: krusgraph plan with the same source checks these against the rows
```

The company is in every key and every link. If it is missing in yours, the landing dropped it; put it back before you join
anything.

## Not read, not tried

- How the mirror names its tables and columns is not on the pages read. The pack knows the names in the SQL database and in
  bc2adls; compare with yours first.
- Shipments, receipts, posted purchase invoices, the chart of accounts, budgets and exchange rates are not in the pack.
- Not yet tried live on a customer's Business Central.

## Sources

- Microsoft Learn: [Business Central in Fabric](https://learn.microsoft.com/en-us/dynamics365/business-central/admin-fabric), read 22 December 2026; [mirroring for SQL
  Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) and [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- The pack's own sources, table by table: [the Dynamics 365 pack](../DYNAMICS365.md). More on the routes:
  [the Nordic guide](../NORDIC-PACK.md#business-central).
- Krusgraph is independent and not affiliated with Microsoft.
