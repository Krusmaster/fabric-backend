<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/fortnox.md: edit that file -->
# Fortnox

Fortnox is a Swedish accounting and invoicing service, and Fabric has no connector for it. The tables you get are the API's
objects, one per document type, loaded by a notebook or a tool. What to get right is the load itself: one company per token,
and a limit on calls.

**Kind:** Business systems. **Keys:** `customers`: `CustomerNumber`; `invoices`: `DocumentNumber`; a voucher needs series + number + year. **Switch:** `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_FORTNOX_PAYMENTS` (the pack, suppliers and payments).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/fortnox](https://krusgraph.com/docs/systems/fortnox).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Fortnox"] --> P["A notebook or tool over the API, or a file export"]
  P --> L["OneLake: tables in a lakehouse, named by whoever loads them"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Fortnox is not in [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview).
- **The REST API** (rule I7), read by a notebook in your own Fabric or by a data-movement tool you already have. It signs in
  with OAuth 2: [Fortnox, authorization](https://www.fortnox.se/developer/authorization) (seen in search results only).
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to Krusgraph's file path.
- **The general ledger** can also come as a SIE type 4 file, which has [a page of its own](SIE4.md).

## Keys to expect

- `customers`: `CustomerNumber`. `articles`: `ArticleNumber`. `suppliers`: `SupplierNumber`.
- `invoices` and `orders`: `DocumentNumber`, each in a series of its own.
- `supplierinvoices`: `GivenNumber`, which is Fortnox's own number. `InvoiceNumber` on the same row is the supplier's.
- A voucher: `VoucherSeries` + `VoucherNumber` + `Year`. An account: `Number` + `Year`.
- `OrganisationNumber` on customers and suppliers is what the match across systems compares.

## What Krusgraph knows

- **A source card**: the objects above, the two routes, the limits and one question the documentation did not answer.
- **A small pack**, behind `KRUSGRAPH_FORTNOX_PAYMENTS`: the keys of six tables (customers, suppliers, customer and supplier
  invoices, and the payments of each) and three links between them.
- **A customer master**, with `KRUSGRAPH_CARD_MASTERS`: `customers`, matched on the organisation number.

## Traps

- **Voucher numbers start again every year.** Series and number without the financial year pair vouchers of different years.
- **Two numbers on a supplier invoice.** Two suppliers can send the same `InvoiceNumber`; only `GivenNumber` is yours.
- **A payment's `InvoiceNumber` is a whole number, the invoice's `DocumentNumber` is text.** They hold the same number, and a
  join has to compare them as text.
- **One company per token.** Several companies mean several loads, and a company column that you add yourself, because no
  field says it.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: customer invoices and
their payments, supplier invoices, orders and vouchers.

With other systems, once a person has accepted the links:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`. With `KRUSGRAPH_FORTNOX_PAYMENTS` too, its invoices follow the customer.
- **Products and suppliers**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `articles`, and `suppliers` with
  `KRUSGRAPH_FORTNOX_PAYMENTS`.
- **Bank payments matched to invoices** by the OCR reference, behind `KRUSGRAPH_PAYMENT_REFS`, when
  [bank files](BANK-FILES.md) are loaded too.

## A first step

Two invoices, one payment, and a payment for an invoice that was never loaded. Save the three files:

`data/customers.csv`:

```csv data/customers.csv
CustomerNumber,Name,OrganisationNumber
1,Alpha AB,556000-0002
2,Bravo AB,556000-0003
```

`data/invoices.csv`:

```csv data/invoices.csv
DocumentNumber,CustomerNumber,Total,OCR
101,1,1250,1012
102,2,400,1020
```

`data/invoicepayments.csv`:

```csv data/invoicepayments.csv
Number,InvoiceNumber,Amount
1,101,1250
2,103,900
```

[Install the command](https://krusgraph.com/local) and run it with the pack's switch on:

```bash
KRUSGRAPH_FORTNOX_PAYMENTS=1 krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
NEEDS A LOOK: 3 of 3 keys unique, 1 of 2 relationships hold without orphans
  key customers(CustomerNumber): unique in all 2 rows
  key invoicepayments(Number): unique in all 2 rows
  key invoices(DocumentNumber): unique in all 2 rows
  invoices.CustomerNumber -> customers: holds for all 2 rows with a value
  invoicepayments.InvoiceNumber -> invoices: 1 of 2 rows (50.0%) point at nothing
Counts and verdicts only, never a row value. Read-only.
```

The payment without an invoice is either a gap in the load or a payment for an older invoice. Either way it is known before
someone reports the receivables.

## Not read, not tried

- Fortnox's own documentation could not be
  opened when this page was written. The field names in the pack were read in a
  public third-party copy of its API document, and the limits (25 calls per 5 seconds; a token for one hour; a refresh token
  for 45 days, used once) in search results. Read them at api.fortnox.se/apidocs before you build.
- Whether invoice rows come with the invoice list, or take one call per invoice, was not found.
- Which number a supplier payment's `InvoiceNumber` holds was not found, so the pack has no link there.
- Not yet tried live.

## Sources

- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), read 27 December 2026.
- Fortnox: [authorization](https://www.fortnox.se/developer/authorization), search result, 22 December 2026; the third-party
  copy of the API document, 27 December 2026.
- In the repository: [the Nordic guide, Fortnox](../NORDIC-PACK.md#fortnox),
  [payments matched to invoices](../PAYMENT-REFERENCES.md).
- Krusgraph is independent and not affiliated with Fortnox.
