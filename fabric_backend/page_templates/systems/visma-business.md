---
name: Visma Business
kind: erp
repo: VISMA-BUSINESS.md
options: SQL Server of your own: mirroring (I4), Copy job (I5); file export (I8)
keys: `Actor`: `CustNo`, for customers alone; `Ord`: `OrdNo`; `OrdLn`: `OrdNo` + `LnNo`
across: Shared customer, by name (switch)
switch: `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match)
route: Mirroring or Copy job from your own SQL Server
lands: a mirrored database, or tables in a lakehouse, in the database's names
---
Visma Business runs on a SQL Server of your own, so this is a database to mirror, not an API to read. Customers and suppliers
share one table there, and orders of all kinds share another. Count either one without a condition and the answer is wrong.

#### The way into Fabric

- **[Mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server)** (rule I4): SQL Server 2016 to 2022 with change data capture through a gateway,
  and 2025 with Azure Arc.
- **Copy job** (I5): SQL Server through the gateway, by a watermark column: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **Look before you move**: [two read-only scripts](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DB-EXPORT.md), behind `KRUSGRAPH_DB_EXPORT`,
  export the metadata and the counts. Your database administrator runs them; {{PRODUCT}} does not connect. This is the step to
  take first here, because it gives the names the card lacks.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to {{PRODUCT}}'s file path.

#### Keys to expect

- `Actor`: `CustNo`, but only among the customers. `SupNo` is the supplier number on the same row.
- `Ord`: `OrdNo`. `OrdLn`: `OrdNo` + `LnNo`.
- The names on the order for its customer, and on the line for its amount, were not found.

#### What {{PRODUCT}} knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`: the three tables, the routes and the questions. Its names come from a search
engine's summary of a third party's guide. No table reference from the vendor was found, so read your own schema first.
**A customer master**, with `KRUSGRAPH_CARD_MASTERS`: `Actor`, by name. There is no pack.

#### Traps

- **Neither number is a key for the whole of `Actor`.** A supplier has `CustNo` 0, a customer `SupNo` 0, and a company can be
  both. Customers are the rows where `CustNo` is above zero.
- **`TrTp` tells a sales order (1) from the others.** A sum over all orders adds purchases to sales.
- **Short names.** `Nm`, `OrdLn` and `TrTp` say little to a rule that reads names. Expect more questions here than from a system
  with long names, and answer them with `keys` and `confirmed`.
- **The change time is two columns**, `ChDt` and `ChTm`. A load by watermark on the date alone reads the last day again.
- **Change data capture in an ERP's database** needs a yes from whoever supports it.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from the checked plan. What these tables carry: orders and their lines, by customer
and by supplier.

With other systems, once a person has accepted the links: **one customer** with `KRUSGRAPH_CARD_MASTERS`, by name and for your
review, until the column with the organisation number is known.

#### A first step

Three customers and three suppliers in five rows, two sales orders and one purchase order. `CustNo` on the order and `Amount` on
the line are assumed names. Save the three files:

```csv data/Actor.csv
CustNo,SupNo,Nm
10001,0,Alpha AB
10002,50002,Bravo AB
0,50001,Delta Supply AB
0,50003,Echo Freight AB
10003,0,Charlie AB
```

```csv data/Ord.csv
OrdNo,CustNo,TrTp
1,10001,1
2,10002,1
3,0,2
```

```csv data/OrdLn.csv
OrdNo,LnNo,Amount
1,1,700
1,2,300
2,1,500
3,1,900
```

[Install the command](/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
PASSED: 1 of 1 keys unique, 1 of 1 relationships hold without orphans
  key Ord(OrdNo): unique in all 3 rows
  OrdLn.OrdNo -> Ord: holds for all 4 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

`Actor` has no key in the answer. That is the finding: neither number is unique. Land the customers as a view of their own (`CustNo`
above zero), give its key with `keys`, and confirm the link from the order. One order then finds no customer: the purchase order.

| Question | SEK |
|---|---|
| Sum over all order lines | 2,400 |
| Sales orders alone (`TrTp` 1) | 1,500 |

The rows are part of [the invented ones the tests run](https://github.com/Krusmaster/fabric-backend/blob/main/tests/fixtures/system_rows.py).

#### Not read, not tried

- Everything about the tables, from the vendor. The column with the organisation number in `Actor` is not known.
- Visma Business NXT is not on this card and was not read.
- Not yet tried live: nothing from Visma Business has been landed in Fabric.

#### Sources

- [A warehouse vendor's integration guide](https://support.bitlogwms.com/support/solutions/articles/2100048597-visma-business), in a search engine's summary, 27 December 2026. The page itself could not be opened.
  npm was searched 28 December 2026 without a result.
- Microsoft Learn: [mirroring from SQL Server](https://learn.microsoft.com/en-us/fabric/mirroring/sql-server) and [the connector
  overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 28 December 2026.
- In the repository: [source cards 2](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SOURCE-CARDS-2.md) and [the database export](https://github.com/Krusmaster/fabric-backend/blob/main/docs/DB-EXPORT.md).
- {{PRODUCT}} is independent and not affiliated with Visma.
