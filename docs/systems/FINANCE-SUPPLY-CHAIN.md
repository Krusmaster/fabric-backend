<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/finance-supply-chain.md: edit that file -->
# Dynamics 365 Finance and Supply Chain

In Dynamics 365 Finance and Supply Chain the legal entity, `DataAreaId`, is part of every business key, and the customer's
name is not on the customer table. Krusgraph has a source card for the system but no pack, so you give it the keys and it
finds the links that follow from them.

**Kind:** Business systems. **Keys:** `CustTable`: `DataAreaId` + `AccountNum`. **Switch:** `KRUSGRAPH_CARD_MASTERS`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/finance-supply-chain](https://krusgraph.com/docs/systems/finance-supply-chain).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Dynamics 365 Finance and Supply Chain"] --> P["Link to Microsoft Fabric, through Dataverse"]
  P --> L["OneLake: shortcuts to the tables in Dataverse's storage"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Link to Microsoft Fabric** (rule I3): an administrator adds the finance and operations tables to the Dataverse link, and
  they appear in a lakehouse as shortcuts: the Microsoft Learn
  page is linked from [the Dynamics 365 source page](https://krusgraph.com/sources/dynamics365).
- **Copy job or pipeline** (I5) reads the data entities through the Dynamics AX connector (OData): [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).

## Keys to expect

- Customer `CustTable`: `DataAreaId` + `AccountNum`. Item `InventTable`: `DataAreaId` + `ItemId`.
- Order `SalesTable`: `DataAreaId` + `SalesId`. Its lines, `SalesLine`, carry the same two columns.
- `RecId` is on every table. It names a row and says nothing about the business, though some links use it: `CustTable.Party`
  holds the `RecId` of the customer's row in `DirPartyTable`.

These names are from general knowledge and marked unverified in the card. Compare them with your own tables.

## What Krusgraph knows

A source card with the customer, item, order, invoice and ledger tables, the two routes and the traps below. With
`KRUSGRAPH_CARD_MASTERS` on, `CustTable` is read as customers in the match across systems, with `VATNum` as the identifier.
There is no pack, so keys and links in a plan come from your answer and from the general rules.

## Traps

- **A key without the legal entity doubles rows.** Customer 1001 can exist in every one. `AccountNum` alone is not a key.
- **The name is somewhere else.** `CustTable` points at the global address book: join `Party` to `DirPartyTable`.
- **`RecId` misleads.** It is unique, so it looks like the key, but no order holds the customer's `RecId`: orders hold
  `CustAccount`.
- **Deleted rows stay.** The Dataverse link keeps them with `IsDelete` true for a while. Leave them out before you count.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) once the plan is checked. What the card's tables carry: orders,
invoices, receivables and the general ledger.

With other systems:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: `CustTable` is matched on the VAT number, and a person accepts the links.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `InventTable`.

## A first step

Two legal entities, `se01` and `no01`, with the same customer number and the same order number in both. Save the three files:

`data/CustTable.csv`:

```csv data/CustTable.csv
DataAreaId,AccountNum,Party,RecId
se01,1001,501,11
se01,1002,502,12
no01,1001,503,13
```

`data/SalesTable.csv`:

```csv data/SalesTable.csv
DataAreaId,SalesId,CustAccount,RecId
se01,SO-1,1001,21
se01,SO-2,1002,22
no01,SO-1,1001,23
```

`data/SalesLine.csv`:

```csv data/SalesLine.csv
DataAreaId,SalesId,LineNum,LineAmount,RecId
se01,SO-1,1,250,31
se01,SO-1,2,100,32
se01,SO-2,1,500,33
no01,SO-1,1,750,34
```

[Install the command](https://krusgraph.com/local) and ask what the names alone give:

```bash
krusgraph relationships --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
3 tables, 0 with keys, 0 relationships
next: krusgraph plan with the same source checks these against the rows
```

Nothing, which is right: no name here says what the key is. Now give `plan_backend` the two keys and the one link whose
column has another name:

```json plan_backend
{"keys": {"CustTable": ["DataAreaId", "AccountNum"], "SalesTable": ["DataAreaId", "SalesId"]},
 "confirmed": [{"source": "SalesTable", "source_cols": ["DataAreaId", "CustAccount"],
                "target": "CustTable", "target_cols": ["DataAreaId", "AccountNum"]}]}
```

```text
3 tables, 2 with keys, 2 relationships
  key CustTable(DataAreaId, AccountNum)  [K1]
  key SalesTable(DataAreaId, SalesId)  [K1]
  SalesTable.DataAreaId+CustAccount -> CustTable.DataAreaId+AccountNum  [confirmed]
  SalesLine.DataAreaId+SalesId -> SalesTable.DataAreaId+SalesId  [R3]
```

The last link was not in your answer: rule R3 found it from the order's key.

## Not read, not tried

- The table and column names were not read in Microsoft's documentation in this version, nor which tables the link lands.
- Not yet tried live. The steps above ran on invented rows.

## Sources

- Microsoft Learn: "Link your Dataverse environment to Microsoft Fabric" (its address is on
  [the Dynamics 365 source page](https://krusgraph.com/sources/dynamics365)), read 22 December 2026; [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read
  27 December 2026.
- The card: [source cards](../INGEST-PLAN.md#the-source-cards), and
  [the Nordic guide](../NORDIC-PACK.md#d365-finance-and-supply-chain-management).
- Krusgraph is independent and not affiliated with Microsoft.
