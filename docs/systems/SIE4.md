<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/sie4.md: edit that file -->
# SIE type 4 files (Swedish accounting export)

SIE is the file format Swedish accounting programs share. Type 4 has the whole ledger: the chart of accounts, the balances and
every voucher with its rows. Because the balances and the vouchers are in the same file, the ledger can be checked against
itself before anyone builds a report on it.

**Kind:** Files and formats. **Keys:** `SIE_VOUCHER`: `COMPANY_ID` + `YEAR_NO` + `SERIES` + `VOUCHER_NO`. **Switch:** `KRUSGRAPH_SIE4`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/sie4](https://krusgraph.com/docs/systems/sie4).

## From the system to Fabric items

```mermaid
flowchart LR
  S["SIE type 4 files (Swedish accounting export)"] --> P["A file from the accounting program, uploaded"]
  P --> L["OneLake: a file, which a notebook writes to twelve tables"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Export and upload** (rule I8): a person exports a type 4 file per company and financial year and puts it in a lakehouse's
  Files. There is no connector and no other route on the card. What a file holds, record by record, and where the
  format was read: [docs/SIE4.md](../SIE4.md).
- **A notebook draft** reads the files and writes twelve tables, in your own Fabric. You run it, and it prints the checks as
  counts.

A type 1, 2 or 3 file has balances and no vouchers.

## Keys to expect

- `SIE_COMPANY`: `COMPANY_ID`, which is the organisation number.
- `SIE_ACCOUNT`: `COMPANY_ID` + `ACCOUNT_NO`.
- `SIE_VOUCHER`: `COMPANY_ID` + `YEAR_NO` + `SERIES` + `VOUCHER_NO`. `SIE_TRANSACTION` adds `ROW_NO`.
- `SIE_BALANCE`: `COMPANY_ID` + `KIND` + `YEAR_NO` + `ACCOUNT_NO`. `KIND` is opening, closing or result.

## What Krusgraph knows

Behind `KRUSGRAPH_SIE4`: a source card, a pack with the keys and links of the twelve tables, the notebook draft, and six checks of
the ledger against itself. The first is that every voucher sums to zero. Others compare the closing balances with the opening
balances and the vouchers. [All six, L1 to L6](../SIE4.md).

## Traps

- **Some rows do not count.** A corrected voucher has added rows (`#RTRANS`), each followed by a plain copy for older programs, and
  removed rows (`#BTRANS`). The tables say which rows count; sum those.
- **An account belongs to its company.** Account 3010 can mean different things in two companies, so accounts are never linked
  across them.
- **Year 0 is the current year of the file.** In next year's file the same year is -1. Join on the dates in `SIE_YEAR` when files
  from several years lie side by side.
- **The letters.** The file is in codepage 437. Read as UTF-8, å, ä and ö come out wrong.
- **A sole trader's organisation number is a personal identity number.** Treat it as personal data.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the twelve tables: the ledger by account, period, department and
project.

With other systems: none yet. The organisation number is not offered to the match in this version. The ledger can be compared
with Business Central's by account and period ([how](../SIE4.md)).

## A first step

Voucher A 2 is missing from the voucher table. Save the three files:

`data/SIE_ACCOUNT.csv`:

```csv data/SIE_ACCOUNT.csv
COMPANY_ID,ACCOUNT_NO,NAME
556000-0002,1930,Bank
556000-0002,3010,Sales
```

`data/SIE_VOUCHER.csv`:

```csv data/SIE_VOUCHER.csv
COMPANY_ID,YEAR_NO,SERIES,VOUCHER_NO
556000-0002,0,A,1
```

`data/SIE_TRANSACTION.csv`:

```csv data/SIE_TRANSACTION.csv
COMPANY_ID,YEAR_NO,SERIES,VOUCHER_NO,ROW_NO,ACCOUNT_NO,AMOUNT
556000-0002,0,A,1,1,1930,1000
556000-0002,0,A,1,2,3010,-1000
556000-0002,0,A,2,1,1930,500
556000-0002,0,A,2,2,3010,-500
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_SIE4=1 krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
NEEDS A LOOK: 3 of 3 keys unique, 1 of 2 relationships hold without orphans
  key SIE_ACCOUNT(COMPANY_ID, ACCOUNT_NO): unique in all 2 rows
  key SIE_TRANSACTION(COMPANY_ID, YEAR_NO, SERIES, VOUCHER_NO, ROW_NO): unique in all 4 rows
  key SIE_VOUCHER(COMPANY_ID, YEAR_NO, SERIES, VOUCHER_NO): unique in all 1 rows
  SIE_TRANSACTION.COMPANY_ID+YEAR_NO+SERIES+VOUCHER_NO -> SIE_VOUCHER: 2 of 4 rows (50.0%) point at nothing
  SIE_TRANSACTION.COMPANY_ID+ACCOUNT_NO -> SIE_ACCOUNT: holds for all 4 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

## Not read, not tried

- The format was read in version 4B (2008), in a public copy, because the publisher's site could not be opened from the session.
  Version 4C (6 August 2025) was not read. Read it before a pilot.
- Which accounting programs export type 4: SIE-gruppen keeps a list, which was not read.
- The notebook draft has not been run in Fabric. Not yet tried live.

## Sources

- SIE file format, version 4B, English edition, 30 September 2008 (SIE-gruppen): a public copy, read 27 December 2026.
- Every record with its section, and the checks: [SIE type 4 files in the repository](../SIE4.md).
- Krusgraph is independent and not affiliated with SIE-gruppen or any accounting program.
