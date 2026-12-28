---
name: Dynamics 365 Finance and Supply Chain
menu: Dynamics 365 Finance
kind: erp
repo: FINANCE-SUPPLY-CHAIN.md
options: Link to Microsoft Fabric through Dataverse (I3); Copy job with Dynamics AX (I5)
keys: `CustTable`: `DataAreaId` + `AccountNum`
across: Shared customer (switch); products
switch: `KRUSGRAPH_CARD_MASTERS`
route: Link to Microsoft Fabric, through Dataverse
lands: shortcuts to the tables in Dataverse's storage
---
In Dynamics 365 Finance and Supply Chain the legal entity, `DataAreaId`, is part of every business key, and the customer's
name is not on the customer table. {{PRODUCT}} has a source card for the system but no pack, so you give it the keys and it
finds the links that follow from them.

#### The way into Fabric

- **Link to Microsoft Fabric** (rule I3): an administrator adds the finance and operations tables to the Dataverse link, and
  they appear in a lakehouse as shortcuts: [Learn, link to Fabric](https://learn.microsoft.com/en-us/power-apps/maker/data-platform/azure-synapse-link-view-in-fabric).
- **Copy job or pipeline** (I5) reads the data entities through the Dynamics AX connector (OData): [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).

#### Keys to expect

- Customer `CustTable`: `DataAreaId` + `AccountNum`. Item `InventTable`: `DataAreaId` + `ItemId`.
- Order `SalesTable`: `DataAreaId` + `SalesId`. Its lines, `SalesLine`, carry the same two columns.
- `RecId` is on every table. It names a row and says nothing about the business, though some links use it: `CustTable.Party`
  holds the `RecId` of the customer's row in `DirPartyTable`.

These names are from general knowledge and marked unverified in the card. Compare them with your own tables.

#### What {{PRODUCT}} knows

A source card with the customer, item, order, invoice and ledger tables, the two routes and the traps below. With
`KRUSGRAPH_CARD_MASTERS` on, `CustTable` is read as customers in the match across systems, with `VATNum` as the identifier.
There is no pack, so keys and links in a plan come from your answer and from the general rules.

#### Traps

- **A key without the legal entity doubles rows.** Customer 1001 can exist in every one. `AccountNum` alone is not a key.
- **The name is somewhere else.** `CustTable` points at the global address book: join `Party` to `DirPartyTable`.
- **`RecId` misleads.** It is unique, so it looks like the key, but no order holds the customer's `RecId`: orders hold
  `CustAccount`.
- **Deleted rows stay.** The Dataverse link keeps them with `IsDelete` true for a while. Leave them out before you count.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) once the plan is checked. What the card's tables carry: orders,
invoices, receivables and the general ledger.

With other systems:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: `CustTable` is matched on the VAT number, and a person accepts the links.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `InventTable`.

#### A first step

Two legal entities, `se01` and `no01`, with the same customer number and the same order number in both. Save the three files:

```csv data/CustTable.csv
DataAreaId,AccountNum,Party,RecId
se01,1001,501,11
se01,1002,502,12
no01,1001,503,13
```

```csv data/SalesTable.csv
DataAreaId,SalesId,CustAccount,RecId
se01,SO-1,1001,21
se01,SO-2,1002,22
no01,SO-1,1001,23
```

```csv data/SalesLine.csv
DataAreaId,SalesId,LineNum,LineAmount,RecId
se01,SO-1,1,250,31
se01,SO-1,2,100,32
se01,SO-2,1,500,33
no01,SO-1,1,750,34
```

[Install the command](/local) and ask what the names alone give:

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

#### Not read, not tried

- The table and column names were not read in Microsoft's documentation in this version, nor which tables the link lands.
- Not yet tried live. The steps above ran on invented rows.

#### Sources

- Microsoft Learn: [link to Microsoft Fabric](https://learn.microsoft.com/en-us/power-apps/maker/data-platform/azure-synapse-link-view-in-fabric), read 22 December 2026; [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read
  27 December 2026.
- The card: [source cards](https://github.com/Krusmaster/fabric-backend/blob/main/docs/INGEST-PLAN.md#the-source-cards), and
  [the Nordic guide](https://github.com/Krusmaster/fabric-backend/blob/main/docs/NORDIC-PACK.md#d365-finance-and-supply-chain-management).
- {{PRODUCT}} is independent and not affiliated with Microsoft.
