<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/dataverse.md: edit that file -->
# Dataverse (Dynamics 365 Sales, Customer Service)

Dataverse is where Dynamics 365 Sales and Customer Service keep accounts, opportunities, orders and cases. Every table has
one GUID as its key, so the keys are easy. The work is in the columns that can point at more than one table, and in the
deleted rows that stay in the lake.

**Kind:** CRM. **Keys:** `account`: `accountid`; the number people know is `accountnumber`. **Switch:** –.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/dataverse](https://krusgraph.com/docs/systems/dataverse).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Dataverse (Dynamics 365 Sales, Customer Service)"] --> P["Link to Microsoft Fabric"]
  P --> L["OneLake: shortcuts to the tables in Dataverse's storage"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Link to Microsoft Fabric** (rule I3): an administrator sets it up in Power Apps. The tables appear in a lakehouse as
  shortcuts and stay in Dataverse's storage. One environment links to one workspace: the Microsoft Learn
  page is linked from [the Dynamics 365 source page](https://krusgraph.com/sources/dynamics365).
- **Copy job or pipeline** (I5) and **Dataflow Gen2** have Dataverse connectors: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **A OneLake shortcut** can point at Dataverse: [Learn, create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut).

## Keys to expect

- Every table: its name and `id`, so `accountid`, `contactid`, `opportunityid`, `salesorderid`.
- A line table has its own id (`salesorderdetailid`) and the header's (`salesorderid`).
- `accountnumber` is the number a person typed. It is often the ERP's customer number, and it can be empty.
- Lookups can be named two ways: `parentaccountid` in the tables, `_parentaccountid_value` through the Web API. Both are read.

## What Krusgraph knows

The Dataverse part of the Dynamics 365 pack, no switch needed: 20 tables with their keys and 73 links. Of those, 43 are plain
and 30 hold only for some of the rows, such as an order whose customer is an account. The pack also knows the columns the
link adds when it lands a table. [The Dynamics 365 source page](https://krusgraph.com/sources/dynamics365) lists them.

## Traps

- **A customer is an account or a contact.** `customerid` holds either, and `customeridtype` says which. Joined to `account`
  alone, every order from a contact is lost.
- **Deleted rows stay for about 30 days** with `IsDelete` true. Leave them out before you count or sum.
- **The header total repeats on the lines.** `totalamount` on an order is already the sum of its lines.
- **A won opportunity is not revenue.** It becomes a quote, an order and an invoice, each with its own total. Added together
  they count one sale several times.
- **Status is a number.** `statecode` and `statuscode` have their labels in other tables, one row per language.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: the pipeline, quotes,
orders, invoices, cases and activities.

With other systems, once a person has accepted the customer links:

- **One customer**: `account`, matched by its number with the ERP's customers, with its orders.
- **Customer 360 and Quote to cash**, behind `KRUSGRAPH_CROSS_PRODUCTS`: cases (`incident`) and invoices, with the open ones
  counted by `statecode`.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `product`.

## A first step

Save this as `columns.csv`. The five last columns of each table are the ones the link adds, and they are how the pack
recognises a Dataverse landing:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
account,accountid,nvarchar
account,name,nvarchar
account,accountnumber,nvarchar
account,Id,nvarchar
account,SinkCreatedOn,datetime2
account,SinkModifiedOn,datetime2
account,IsDelete,bit
account,versionnumber,bigint
salesorder,salesorderid,nvarchar
salesorder,customerid,nvarchar
salesorder,customeridtype,nvarchar
salesorder,totalamount,decimal
salesorder,Id,nvarchar
salesorder,SinkCreatedOn,datetime2
salesorder,SinkModifiedOn,datetime2
salesorder,IsDelete,bit
salesorder,versionnumber,bigint
salesorderdetail,salesorderdetailid,nvarchar
salesorderdetail,salesorderid,nvarchar
salesorderdetail,extendedamount,decimal
salesorderdetail,Id,nvarchar
salesorderdetail,SinkCreatedOn,datetime2
salesorderdetail,SinkModifiedOn,datetime2
salesorderdetail,IsDelete,bit
salesorderdetail,versionnumber,bigint
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (3 tables) (schema dbo, 3 tables)
3 tables, 3 with keys, 1 relationships
  key account(accountid)  [Dynamics 365 pack]
  key salesorder(salesorderid)  [Dynamics 365 pack]
  key salesorderdetail(salesorderdetailid)  [Dynamics 365 pack]
  salesorderdetail.salesorderid -> salesorder.salesorderid  [Dynamics 365 pack]
next: krusgraph plan with the same source checks these against the rows
```

The link from the order to the account is missing on purpose. It holds only where `customeridtype` says account, so the pack
lists it as a filtered link for a person to use, and does not apply it to every row.

## Not read, not tried

- That the lakehouse names every lookup column by its logical name is on no page read. Look at your tables first.
- Learn's pages differ on how long a deleted row stays (28 or about 30 days).
- Not yet tried live on a customer's Dataverse.

## Sources

- Microsoft Learn: "Link your Dataverse environment to Microsoft Fabric" (its address is on
  [the Dynamics 365 source page](https://krusgraph.com/sources/dynamics365)) and [create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut), read 22 December 2026; [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- The pack's own sources, table by table: [the Dynamics 365 pack](../DYNAMICS365.md).
- Krusgraph is independent and not affiliated with Microsoft.
