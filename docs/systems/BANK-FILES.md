<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/bank-files.md: edit that file -->
# Bank files (camt.053, camt.054, pain.001, BgMax)

A bank file is a nested document: a statement holds entries, an entry holds transactions, and a transaction holds references. A
report needs them as tables. Krusgraph knows how to lay out four formats as six tables, and which of the amounts to sum.

**Kind:** Files and formats. **Keys:** `BANK_ENTRY`: `STATEMENT_ID` + `ENTRY_NO`, the entry's place in its statement. **Switch:** `KRUSGRAPH_BANK_FILES`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/bank-files](https://krusgraph.com/docs/systems/bank-files).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Bank files (camt.053, camt.054, pain.001, BgMax)"] --> P["A shortcut to the file folder, or an upload"]
  P --> L["OneLake: files, which a notebook writes to six tables"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **A OneLake shortcut** (rule I2) to the folder the files land in: SharePoint, OneDrive or ADLS Gen2. They stay files: [Learn,
  create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut).
- **Upload** (I8) to a lakehouse's Files.
- **A notebook draft** then reads the files and writes the six tables, in your own Fabric. You run it.
- **Dataflow Gen2** (I6) has an XML connector for the camt and pain files: [Learn, XML](https://learn.microsoft.com/en-us/power-query/connectors/xml). How it reads a camt file was
  not tried. BgMax is fixed-width text, which no connector reads as columns.

## Keys to expect

- `BANK_ACCOUNT`: `ACCOUNT_ID`, which is the IBAN when there is one.
- `BANK_STATEMENT`: `STATEMENT_ID`.
- `BANK_ENTRY`: `STATEMENT_ID` + `ENTRY_NO`. The number is the entry's place in the file.
- `BANK_TRANSACTION`: the entry's key + `TX_NO`. `BANK_REFERENCE` adds `REF_NO`, and `BANK_COUNTERPARTY` adds `ROLE`.

## What Krusgraph knows

Behind `KRUSGRAPH_BANK_FILES`: two source cards (the ISO 20022 files, and BgMax), a pack with the keys and links of the six tables,
and the notebook draft. With `KRUSGRAPH_PAYMENT_REFS` too, payments are matched to invoices by the reference both carry.

## Traps

- **Entries and transactions hold the same money.** An entry of 5,000 can be one deposit with twelve payments inside. Sum the
  entries or the transactions, never both, and never the entry over a join.
- **`EndToEndId` is not a key.** The payer chose it, so it can repeat, and `NOTPROVIDED` means there was none.
- **A failed check digit is not a match.** An OCR reference that fails its check is kept, and never used to find an invoice.
- **One account, several currencies.** Sum per currency only.
- **Private persons pay too.** The counterparty's name and IBAN are personal data then. Krusgraph masks them and leaves them out of
  drafted queries.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the six tables: money in and out per account, day and currency.

With other systems:

- **Payments matched to invoices**, behind `KRUSGRAPH_PAYMENT_REFS`: a reference with a valid check digit is a link a person can
  accept; an invoice number found in the text goes to a person. The invoices come from [Fortnox](FORTNOX.md) or from
  Peppol files. [The rules](../PAYMENT-REFERENCES.md).
- **No customer match**: a counterparty is not matched to your customers.

## A first step

One statement with two entries, and three transactions in the first. Save the four files:

`data/BANK_ACCOUNT.csv`:

```csv data/BANK_ACCOUNT.csv
ACCOUNT_ID,CURRENCY
ACC-1,SEK
```

`data/BANK_STATEMENT.csv`:

```csv data/BANK_STATEMENT.csv
STATEMENT_ID,ACCOUNT_ID
ST-1,ACC-1
```

`data/BANK_ENTRY.csv`:

```csv data/BANK_ENTRY.csv
STATEMENT_ID,ENTRY_NO,AMOUNT,CURRENCY
ST-1,1,5000,SEK
ST-1,2,1200,SEK
```

`data/BANK_TRANSACTION.csv`:

```csv data/BANK_TRANSACTION.csv
STATEMENT_ID,ENTRY_NO,TX_NO,AMOUNT
ST-1,1,1,2000
ST-1,1,2,2500
ST-1,1,3,500
ST-1,2,1,1200
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_BANK_FILES=1 krusgraph plan --folder data --human
```

```text
source: 4 table(s) from data (schema data, 4 tables)
PASSED: 4 of 4 keys unique, 3 of 3 relationships hold without orphans
  key BANK_ACCOUNT(ACCOUNT_ID): unique in all 1 rows
  key BANK_ENTRY(STATEMENT_ID, ENTRY_NO): unique in all 2 rows
  key BANK_STATEMENT(STATEMENT_ID): unique in all 1 rows
  key BANK_TRANSACTION(STATEMENT_ID, ENTRY_NO, TX_NO): unique in all 4 rows
  BANK_STATEMENT.ACCOUNT_ID -> BANK_ACCOUNT: holds for all 1 rows with a value
  BANK_ENTRY.STATEMENT_ID -> BANK_STATEMENT: holds for all 2 rows with a value
  BANK_TRANSACTION.STATEMENT_ID+ENTRY_NO -> BANK_ENTRY: holds for all 4 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

The entries sum to 6,200, and so do the transactions. Joined and summed on the entry's amount the answer is 16,200.

## Not read, not tried

- The message definitions and each bank's own guide. A bank narrows the standard, so read its guide before a pilot.
- BgMax was read in two open-source parsers, not in the bank's manual.
- The notebook draft has not been run in Fabric. Not yet tried live.

## Sources

- Microsoft Learn: [create a shortcut](https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/create-shortcut) and [the XML connector](https://learn.microsoft.com/en-us/power-query/connectors/xml), read 27 December 2026.
- Every field with where it was read: [bank files](../BANK-FILES.md).
- Krusgraph is independent and not affiliated with any bank, Bankgirot or the ISO 20022 organisation.
