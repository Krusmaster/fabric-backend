<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/spiris.md: edit that file -->
# Spiris (formerly Visma eEkonomi)

Spiris is a Swedish accounting service that has been called Visma eEkonomi and Visma eAccounting, and the card answers to all
three names. If the ledger is what you need, a SIE type 4 file may be enough, and the API is not needed at all.

**Kind:** Business systems. **Keys:** `customers`, `customerinvoices`, `articles`: `Id`; people see `CustomerNumber`, `InvoiceNumber` and `Number`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/spiris](https://krusgraph.com/docs/systems/spiris).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Spiris (formerly Visma eEkonomi)"] --> P["A notebook or tool over the API, or a SIE file"]
  P --> L["OneLake: tables in a lakehouse, named by whoever loads them"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Spiris is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **[The REST API](https://www.npmjs.com/package/@accounty/e-accounting)** (rule I7), read by a notebook in your own Fabric or by a data-movement tool you already have. The link is
  to a third party's client.
- **The generic REST source** in Copy job and pipelines may do. Whether it fits Spiris's paging and sign-in was not read.
- **A SIE type 4 file** (I8) for the ledger: every voucher, but no customers and no invoices. [It has a page of its own](SIE4.md).
  Which menu in Spiris writes it was not read.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to Krusgraph's file path.

## Keys to expect

- `customers`, `customerinvoices` and `articles`: `Id`. The numbers people see are `CustomerNumber`, `InvoiceNumber` and `Number`.
- `customerinvoices.CustomerId` is the customer's `Id`, not the customer number.
- `CorporateIdentityNumber`, `VatNumber` and a GLN on the customer are what the match across systems compares.

## What Krusgraph knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`: the three objects, the routes and the questions. The names were read in third
parties' clients, not on the vendor's own pages, so the card marks them unverified. **A customer master** with
`KRUSGRAPH_CARD_MASTERS` and **a product master** with `KRUSGRAPH_CONCEPT_MASTERS`. There is no pack.

## Traps

- **The amount holds the VAT.** Revenue is `TotalAmountInvoiceCurrency` less `VatAmountInvoiceCurrency`.
- **The amount is in the invoice's currency**, as the name says. `CurrencyRate` is on the row.
- **Credit invoices lie among the invoices** (`IsCreditInvoice`). Whether their amounts are negative was not read: look first.
- **No row says which company it is from.** With two companies in one table, customer 1 is two customers. Add a company column
  when you land them.
- **GLN has moved.** The client describes `GLN` as obsolete for `EdiGlnNumber`. Krusgraph reads both as a GLN in the match.
- **Private customers.** With `IsPrivatePerson` true, the name and the organisation number are a person's. Drafts for tax-reduced
  household work (ROT and RUT) also hold persons.
- **Invoicing or cash method** (`BookkeepingMethod` on the fiscal year). Ask which, before you compare invoices with the ledger.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: invoiced and unpaid amounts by
customer, and articles.

With other systems, once a person has accepted the links: **one customer** with `KRUSGRAPH_CARD_MASTERS`, on organisation number,
VAT number, GLN and web address, and **products** with `KRUSGRAPH_CONCEPT_MASTERS`, by `Number`.

## A first step

Two customers and three invoices, one of them in euros. Save the two files:

`data/customers.csv`:

```csv data/customers.csv
Id,CustomerNumber,Name
c-1,1,Alpha AB
c-2,2,Bravo AB
```

`data/customerinvoices.csv`:

```csv data/customerinvoices.csv
Id,CustomerId,InvoiceNumber,CurrencyCode,TotalAmountInvoiceCurrency,VatAmountInvoiceCurrency
i-1,c-1,1001,SEK,1250,250
i-2,c-1,1002,SEK,2500,500
i-3,c-2,1003,EUR,100,0
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 2 table(s) from data (schema data, 2 tables)
PASSED: 2 of 2 keys unique, 1 of 1 relationships hold without orphans
  key customerinvoices(Id): unique in all 3 rows
  key customers(Id): unique in all 2 rows
  customerinvoices.CustomerId -> customers: holds for all 3 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

The link holds. The sum needs two more columns than its name suggests:

| Question | Answer |
|---|---|
| Sum of `TotalAmountInvoiceCurrency` | 3,850: kronor and euros added, with VAT |
| Invoiced in SEK without VAT | 3,000 |

The rows are part of [the invented ones the tests run](../../tests/fixtures/system_rows.py).

## Not read, not tried

- The vendor's API description could not be opened: read the sign-in, the limits and every name there before you build.
- Not yet tried live: nothing from Spiris has been landed in Fabric.

## Sources

- Third parties' open clients, read 28 December 2026: [@accounty/e-accounting](https://www.npmjs.com/package/@accounty/e-accounting) 0.2.4 on npm (MIT) and [visma](https://pypi.org/project/visma/) 0.1.0 on PyPI
  (BSD, from 2018). Another client was read 27 December 2026.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
- In the repository: [source cards 2](../SOURCE-CARDS-2.md) and [SIE type 4 files](../SIE4.md).
- Krusgraph is independent and not affiliated with Spiris or Visma.
