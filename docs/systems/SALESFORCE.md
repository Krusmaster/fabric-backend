<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/salesforce.md: edit that file -->
# Salesforce (and Younium beside it)

Every Salesforce object has the same key, a column named `Id`, and that is why names alone go wrong: `Id` in one table and
`Id` in the next are different things. Krusgraph has a pack for the standard objects, and one for Younium's subscription
tables when they sit beside them.

**Kind:** CRM. **Keys:** `Account`: `Id`; the number people know is `AccountNumber`. **Switch:** –.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/salesforce](https://krusgraph.com/docs/systems/salesforce).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Salesforce (and Younium beside it)"] --> P["Copy job, or Dataflow Gen2"]
  P --> L["OneLake: tables in a lakehouse, one per object"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Copy job or pipeline** (rule I5): "Salesforce objects" and Salesforce Service Cloud are sources: [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **Dataflow Gen2** (I6) reads objects and reports: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **Mirroring**: Salesforce is not on [the mirroring list](https://learn.microsoft.com/en-us/fabric/mirroring/overview).
- **Younium**: no way in was read. Its tables are read once somebody has loaded them.

## Keys to expect

- `Id` on every object: `Account`, `Contact`, `Opportunity`, `OpportunityLineItem`, `Order`, `Case`.
- A link is the other object's name and `Id`: `Opportunity.AccountId` is `Account.Id`.
- `AccountNumber` is free text that someone filled in, or did not. It is what the match with an ERP starts from.
- Younium: `id` on each table, and `accounts.external_crm_id` holds the Salesforce account's `Id`.

## What Krusgraph knows

Two packs, no switch needed. The Salesforce pack has 21 standard objects with keys, links and traps. The Younium pack has
accounts, subscriptions and their versions, charges, invoices and payments, and the link to `Account`. [The Salesforce source
page](https://krusgraph.com/sources/salesforce) lists the objects. Custom objects (`__c`) are read by the general rules.

## Traps

- **`Amount` on an opportunity is already the sum of its products.** Join the lines and sum it, and it counts once per line.
- **An id has 15 or 18 characters.** The API gives 18 and many reports show 15. A pasted 15-character id finds nothing in a
  table loaded by the API.
- **`WhoId` and `WhatId` point at many objects.** An activity's `WhatId` can be an account, an opportunity or a case. Rows that
  do not match one table are not orphans.
- **A line has no product of its own.** It names a price book entry, which names the product.
- **A forecast is not an invoice.** The standard objects hold no invoices. Won opportunities and invoiced amounts are two
  measures.
- **A Younium subscription has versions.** Summed without a date, each change to it counts again.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these objects carry: the pipeline, quotes,
orders, cases, campaigns and activities; with Younium, subscriptions and their invoices.

With other systems, once a person has accepted the customer links:

- **One customer**: `Account` with the ERP's customers, and the opportunities under it.
- **Customer 360 and Quote to cash**, behind `KRUSGRAPH_CROSS_PRODUCTS`: won opportunities, `Order` and `Case`.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `Product2`.

## A first step

Save this as `columns.csv`:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
Account,Id,nvarchar
Account,Name,nvarchar
Account,AccountNumber,nvarchar
Contact,Id,nvarchar
Contact,AccountId,nvarchar
Opportunity,Id,nvarchar
Opportunity,AccountId,nvarchar
Opportunity,StageName,nvarchar
Opportunity,Amount,decimal
OpportunityLineItem,Id,nvarchar
OpportunityLineItem,OpportunityId,nvarchar
OpportunityLineItem,TotalPrice,decimal
Case,Id,nvarchar
Case,AccountId,nvarchar
Case,ContactId,nvarchar
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (5 tables) (schema dbo, 5 tables)
5 tables, 5 with keys, 5 relationships
  key Account(Id)  [Salesforce pack]
  key Contact(Id)  [Salesforce pack]
  key Opportunity(Id)  [Salesforce pack]
  key OpportunityLineItem(Id)  [Salesforce pack]
  key Case(Id)  [Salesforce pack]
  Contact.AccountId -> Account.Id  [Salesforce pack]
  Opportunity.AccountId -> Account.Id  [Salesforce pack]
  OpportunityLineItem.OpportunityId -> Opportunity.Id  [Salesforce pack]
  Case.AccountId -> Account.Id  [Salesforce pack]
  Case.ContactId -> Contact.Id  [Salesforce pack]
next: krusgraph plan with the same source checks these against the rows
```

Five tables, one key name, and each link goes to the right one.

## Not read, not tried

- Salesforce's limits on its Bulk API (a daily number of jobs, a daily size) were seen in search results only. Ask what your
  organisation has left before a first full load.
- No route for Younium was read.
- Not yet tried live on a customer's Salesforce.

## Sources

- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) and [the mirroring overview](https://learn.microsoft.com/en-us/fabric/mirroring/overview), read 27 December 2026.
- The packs' own sources, object by object: [the Salesforce pack](../SALESFORCE.md) and
  [the Younium pack](../YOUNIUM-SALESFORCE.md).
- Krusgraph is independent and not affiliated with Salesforce or Younium.
