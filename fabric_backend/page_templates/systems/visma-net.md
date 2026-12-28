---
name: Visma.net
kind: erp
repo: VISMA-NET.md
options: No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8)
keys: `customer`: `number`; `customerdocument`: `documentType` + `referenceNumber`; `salesorder`: `orderType` + `orderNo`
across: Shared customer; products (switches)
switch: `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products)
route: A notebook or tool over the API, or a file export
lands: tables in a lakehouse, named by whoever loads them
---
In Visma.net the customer ledger is one list of everything: invoices, credit notes, payments, write-offs and refunds. A payment
and its invoice can have the same number, so the number alone is not a key, and a plain sum adds what was paid to what was owed.

#### The way into Fabric

- **No connector.** Visma.net is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **[The REST API](https://www.nuget.org/packages/Visma.net)** (rule I7), read by a notebook in your own Fabric or by a data-movement tool you already have. The link is
  to a third party's client.
- **The generic REST source** in Copy job and pipelines may do. Whether it fits Visma.net's paging and sign-in was not read.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to {{PRODUCT}}'s file path.

#### Keys to expect

- `customer`: `number`. `internalId` is the API's own number for the same customer.
- `customerdocument`: `documentType` + `referenceNumber`. `customerinvoice`: `referenceNumber`.
- `salesorder`: `orderType` + `orderNo`. `inventory`: `inventoryNumber`.
- The customer lies inside each document: keep its number when you flatten the rows.

#### What {{PRODUCT}} knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`: the objects above, the route and the questions. The names were read with third
parties, not on Visma's own pages, so the card marks each of them unverified. **A customer master** with `KRUSGRAPH_CARD_MASTERS`,
on `corporateId`, `vatRegistrationId` and `gln`, and **a product master** with `KRUSGRAPH_CONCEPT_MASTERS`. There is no pack.

#### Traps

- **`documentType` tells the documents apart.** Without it, `amount` adds a payment to the invoice it pays.
- **A document on hold is not a debt yet.** `status` is Hold, Balanced, Voided, Open, Closed and more. Read it before you sum
  `balance`.
- **Two currencies on each row.** `amount` and `balance` are in the company's currency, `amountInCurrency` and
  `balanceInCurrency` in the document's own.
- **Two numbers for one customer.** Both are unique, and the documents point at `number`. Say that the key is `number`.
- **Branches.** One company can have several, each with its own organisation number and VAT number.
- **A supplier's `corporateId` is described as a national insurance number.** For a sole trader it is a person's identity number:
  treat it as personal data.
- **The customer's organisation number belongs to its default location.** Another location can have another.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from the checked plan. What these tables carry: receivables by customer and age,
invoiced amounts, orders and items.

With other systems, once a person has accepted the links: **one customer** with `KRUSGRAPH_CARD_MASTERS`, and **products** with
`KRUSGRAPH_CONCEPT_MASTERS`, by `inventoryNumber`.

#### A first step

Two customers and five ledger documents. Payment 20001 has the number of the invoice it pays. Save the two files:

```csv data/customer.csv
number,internalId,name
10001,501,Alpha AB
10002,502,Bravo AB
```

```csv data/customerdocument.csv
documentType,referenceNumber,customer,status,amount,balance
Invoice,20001,10001,Open,1250,250
Payment,20001,10001,Closed,1000,0
Invoice,20002,10002,Closed,500,0
CreditNote,20003,10002,Closed,500,0
Invoice,20004,10002,Hold,800,800
```

[Install the command](/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 2 table(s) from data (schema data, 2 tables)
PASSED: 0 of 0 keys unique, 0 of 0 relationships hold without orphans
Counts and verdicts only, never a row value. Read-only.
```

Read the numbers, not the first word: 0 of 0 means that nothing was found to check. No name says which column is the key. You
know, so say it to `plan_backend`:

```json plan_backend
{"keys": {"customer": ["number"], "customerdocument": ["documentType", "referenceNumber"]},
 "confirmed": [{"source": "customerdocument", "source_cols": ["customer"],
    "target": "customer", "target_cols": ["number"]}]}
```

```text
2 tables, 2 with keys, 1 relationships
  key customer(number)  [K1]
  key customerdocument(documentType, referenceNumber)  [K1]
  customerdocument.customer -> customer.number  [confirmed]
```

And the ledger's four sums:

| Question | SEK |
|---|---|
| Sum of `amount` over every document | 4,050 |
| Invoices less credit notes, not on hold | 1,250 |
| Sum of `balance` over every document | 1,050 |
| Owed on open documents | 250 |

The rows are part of [the invented ones the tests run](https://github.com/Krusmaster/fabric-backend/blob/main/tests/fixtures/system_rows.py).

#### Not read, not tried

- Visma's own API description could not be opened: read the sign-in, the limits and every name there before you build.
- Whether a credit note's amount is negative in a real company was not read. In the example it is positive.
- Not yet tried live: nothing from Visma.net has been landed in Fabric.

#### Sources

- [Visma.net](https://www.nuget.org/packages/Visma.net) 4.2.1 on NuGet, a third party's open client (MIT), read 28 December 2026.
- [A third party's copy of the vendor's API description](https://github.com/APIs-guru/openapi-directory/blob/main/APIs/visma.net/9.66.02.1023/openapi.yaml), version 9.66.02.1023, read 27 December 2026.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
- In the repository: [source cards 2](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SOURCE-CARDS-2.md) and [the Nordic guide](https://github.com/Krusmaster/fabric-backend/blob/main/docs/NORDIC-PACK.md).
- {{PRODUCT}} is independent and not affiliated with Visma.
