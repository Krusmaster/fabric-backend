---
name: Oracle NetSuite
kind: erp
repo: NETSUITE.md
options: No connector in Fabric (L); a third party's tool for open mirroring (L); a tool you have (I7); file export (I8)
keys: None on the card; `id` on each table, in the names third parties give
across: None by name; a customer table of your own (`KRUSGRAPH_OWN_MASTERS`)
switch: `KRUSGRAPH_SOURCE_CARDS2` (the card)
route: A data-movement tool you have, or a file export
lands: tables in a lakehouse or a mirrored database, named by the tool that loads them
---
NetSuite keeps every document in one table: orders, invoices, purchase orders and receipts. Among the lines of each is one that
stands for the document itself. Sum all of it and the same sale counts several times.

#### The way into Fabric

- **No connector.** NetSuite is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **Open mirroring by a third party's tool**: [Learn's page on open mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-partners-ecosystem)
  names one that reads NetSuite. It is a product you buy from someone else.
- **A data-movement tool you already have** (rule I7): the card proposes it when you say you have one.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to {{PRODUCT}}'s file path.

#### Keys to expect

These names come from third parties' packages, not from Oracle. Use them to read your own tables, not instead of doing so.

- `transaction`: `id`. The number people see is `tranid`. `entity` is the customer or the supplier.
- `transactionline`: the line, with `mainline`, `taxline` and `shipping`.
- `customer`, `vendor`, `item`, `subsidiary`, `currency` and `account`: `id`.

#### What {{PRODUCT}} knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`, with the routes, the traps and the questions, and no list of objects: Oracle's
catalogue of records could not be opened, so the card proposes no table. There is no pack and no customer master.

#### Traps

- **One table for every document**, told apart by `type`: `SalesOrd`, `CustInvc`, `PurchOrd`, `VendBill`, `ItemShip`. An order
  and its invoice are two rows for one sale.
- **The main line.** The line with `mainline` 'T' is the document. Next to it are the item lines, and lines for tax and shipping.
- **True and false are 'T' and 'F'**, as text. A filter on 1 or `true` finds nothing.
- **`entity` can be a customer or a supplier**, by the document's type.
- **Subsidiaries and currencies.** One NetSuite can hold several companies, and `foreigntotal` is in the document's own currency.
- **Custom fields** have names that begin `custbody_`, `custcol_` or `custentity_`. The label is somewhere else.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from the checked plan. What these tables carry: orders, invoices, purchases and
receipts by customer, supplier, item and subsidiary.

With other systems: not by itself, since the card names no customer table. A customer table of your own can be a side in the
match by [the names it has](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SWITCHES.md), with `KRUSGRAPH_OWN_MASTERS`.

#### A first step

Two customers, one order, two invoices and five lines. On the line, `transaction` and `amount` are assumed names, and so is
`companyname`. Save the three files:

```csv data/customer.csv
id,companyname
7,Alpha AB
8,Bravo AB
```

```csv data/transaction.csv
id,tranid,type,entity,foreigntotal
1,SO1,SalesOrd,7,1250
2,INV1,CustInvc,7,1250
3,INV2,CustInvc,8,500
```

```csv data/transactionline.csv
id,transaction,mainline,taxline,amount
1,2,T,F,1250
2,2,F,F,1000
3,2,F,T,250
4,3,T,F,500
5,3,F,F,500
```

[Install the command](/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
PASSED: 3 of 3 keys unique, 0 of 0 relationships hold without orphans
  key customer(id): unique in all 2 rows
  key transaction(id): unique in all 3 rows
  key transactionline(id): unique in all 5 rows
Counts and verdicts only, never a row value. Read-only.
```

The keys hold, and that is all `PASSED` says here: there is no link to count. The names say too little about the two that exist.
`entity` names no table, and a column called `transaction`, next to a key called `id`, could as well hold the document's number.
`tranid` is that number, not a link. A person who knows the system confirms the two to `plan_backend`:

```json plan_backend
{"confirmed": [{"source": "transaction", "source_cols": ["entity"],
    "target": "customer", "target_cols": ["id"]},
  {"source": "transactionline", "source_cols": ["transaction"],
    "target": "transaction", "target_cols": ["id"]}]}
```

```text
3 tables, 3 with keys, 2 relationships
  key customer(id)  [K2]
  key transaction(id)  [K2]
  key transactionline(id)  [K2]
  transaction.entity -> customer.id  [confirmed]
  transactionline.transaction -> transaction.id  [confirmed]
```

Now the lines meet their documents, and the documents their customers. And the sums:

| Question | Amount |
|---|---|
| Sum over all lines | 3,500 |
| Item lines alone | 1,500 |
| Sum of `foreigntotal` over all documents | 3,000 |
| Invoices alone, with tax | 1,750 |

The rows are part of [the invented ones the tests run](https://github.com/Krusmaster/fabric-backend/blob/main/tests/fixtures/system_rows.py).

#### Not read, not tried

- Oracle's own documentation. Its packages for developers on npm were read, and name no table.
- Whether a line's amount is negative on a sale. Look before you sum.
- Not yet tried live: nothing from NetSuite has been landed in Fabric.

#### Sources

- Third parties' open packages on npm, read 28 December 2026: [@lysi/netsuite-mcp](https://www.npmjs.com/package/@lysi/netsuite-mcp) 0.1.0 and netsuite-dev-mcp 1.2.1 (both MIT).
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
  Also [open mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/open-mirroring-partners-ecosystem) (29 May 2026).
- In the repository: [source cards 2](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SOURCE-CARDS-2.md).
- {{PRODUCT}} is independent and not affiliated with Oracle.
