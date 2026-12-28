# SIE type 4 files as a source (experimental)

Written 27 December 2026 by round SIE1. Behind the operator switch `KRUSGRAPH_SIE4` (off by default; off, every answer
is the same as before). The modules are `fabric_backend/sie4.py` and `fabric_backend/sie_parse.py`; the source card is
`fabric_backend/sie_data/cards/sie4.json`; the pack is `fabric_backend/sie_data/packs/sie4/sie4.json`; the tests are
`tests/test_sie1_sie4.py`. Not yet tried live.

A SIE file is the export format Swedish accounting programs share for the general ledger. Type 4 carries the chart of
accounts, the balances and every voucher with its rows. With the switch on:

- the ingest plan (`ingest_plan_draft`, with `KRUSGRAPH_INGEST_PLAN=1` too) has a source card `sie4` with one route,
  rule I8: a person exports a SIE type 4 file from the
  accounting program and puts it in a lakehouse's Files;
- the pack `sie4` gives the twelve tables the parser writes their keys and links, as for any pack, so `plan_backend`
  and `validate_plan` read and count them like the other packs' tables;
- `sie4.notebook_draft()` is a PySpark notebook draft that reads the files into those tables in the customer's own
  Fabric and prints the checks below as counts. Nothing is created and nothing runs from Krusgraph. The ingest plan
  names the draft (what it writes and the source's digest); the source itself is too long for the plan's answer, and no
  tool hands it over in this version.

Which programs export SIE type 4 is an estimate (S), not read in a source. SIE-gruppen keeps a list of programs it has
tested; that list was not read, and Krusgraph makes no claim about it.

## 1. Sources and read dates

| Source | Read | What was read |
|---|---|---|
| SIE file format version 4B, 30 September 2008, English edition (SIE-gruppen) | 27 December 2026: a copy of SIE 4B (English, 2008-09-30) in a public GitHub repository, read at commit 2a4754f, PDF sha256 `e3ceda54c4675a1f4970f426249dc0606acb142b82c316c2748ac7094653840f`. The publisher's own address for 4B is sie.se (the Swedish edition), which was refused from the session | Sections 5 to 12: the file format, the compulsory and optional items, reading rules, objects, quantities, the control total, and every record type |
| SIE file format version 4C, 2025-08-06 (sie.se) | **not read**: sie.se was refused from the session, and no copy of 4C was found | Nothing. What 4C changes is not known here; read it before a pilot |
| Microsoft Learn, "Explore the lakehouse data with a notebook" (updated 4 August 2026) | 27 December 2026 | A relative path in a notebook's code is served from the default lakehouse at run time |
| Microsoft Learn, "How to use notebooks" (updated 4 August 2026) | 27 December 2026 | The default lakehouse is mounted to the notebook's working directory and can be read with a local path |

The notebook reads the files with Spark's `binaryFile` source. Apache Spark's documentation of it was not read in this
round, and the draft has not run in Fabric.

The record formats below are written in this repository's own words from 4B. No text of the specification is copied.

### 1.1 Per record type (all from 4B, read 27 December 2026)

| Record | 4B section | Read into | Fields read |
|---|---|---|---|
| `#FLAGGA` | 11, #FLAGGA | `SIE_COMPANY.FLAG` | 0 or 1; the first record of a file (a note when it is not) |
| `#FORMAT` | 5.8, 11 #FORMAT | `SIE_COMPANY.FORMAT` | only PC8 is permitted; any other value is a problem with its line |
| `#SIETYP` | 11, #SIETYP | `SIE_COMPANY.SIE_TYPE` | the file type, 1 to 4 |
| `#PROGRAM`, `#GEN` | 11 | `SIE_COMPANY.PROGRAM`, `PROGRAM_VERSION`, `GENERATED_ON` | program name and version; the date (the signature is not read) |
| `#FNAMN` | 11, #FNAMN | `SIE_COMPANY.NAME` | the company's legal name |
| `#ORGNR` | 11, #ORGNR | `SIE_COMPANY.ORGNR`, `ORGNR_ACQ_NO`, `ORGNR_ACT_NO`, and `COMPANY_ID` | the number with a hyphen after the sixth digit; the acquisition and activity numbers when given |
| `#FTYP`, `#FNR`, `#BKOD`, `#KPTYP` | 11 | `SIE_COMPANY.COMPANY_TYPE`, `FNR`, `SNI_CODE`, `CHART_TYPE` | as written |
| `#VALUTA` | 11, #VALUTA | `SIE_COMPANY.CURRENCY` and the `CURRENCY` of every balance and row | ISO 4217; SEK when the file has none (`CURRENCY_STATED` false) |
| `#RAR` | 11, #RAR | `SIE_YEAR` | year number (0 current, -1 previous, and so on), start and end dates |
| `#KONTO`, `#KTYP`, `#ENHET` | 11 | `SIE_ACCOUNT` | numeric account number, name; type T, S, K or I; unit. `#KTYP` and `#ENHET` need a `#KONTO` before them |
| `#SRU` | 11, #SRU | `SIE_ACCOUNT_SRU` | one row per code; an account can have several |
| `#DIM`, `#UNDERDIM` | 8.1-8.17, 11 | `SIE_DIMENSION` | number, name, superior dimension; a reserved number used without a declaration is added with `DECLARED` false |
| `#OBJEKT` | 8.8, 8.13, 11 | `SIE_OBJECT` | dimension, object number, name |
| `#IB`, `#UB`, `#RES` | 5.16, 5.17, 11 | `SIE_BALANCE` (`KIND`) | year number, account, balance, quantity |
| `#PSALDO` | 11, #PSALDO | `SIE_PERIOD_BALANCE` without an object, `SIE_OBJECT_BALANCE` with one | year number, period YYYYMM, account, one object or none, change in the period, quantity |
| `#OIB`, `#OUB` | 11 | `SIE_OBJECT_BALANCE` (`KIND`) | year number, account, one object, balance, quantity |
| `#VER` | 11, #VER | `SIE_VOUCHER` | series, number (either may be empty in an import file), date, text, registration date, signature |
| `#TRANS` | 8.21, 11 #TRANS | `SIE_TRANSACTION`, `SIE_TRANSACTION_OBJECT` | account, object list, amount, date (the voucher's when none), text, quantity, signature |
| `#RTRANS` | 11, #RTRANS | `SIE_TRANSACTION` with `KIND` RTRANS | as `#TRANS`; it is followed by an identical `#TRANS` for older readers |
| `#BTRANS` | 11, #BTRANS | `SIE_TRANSACTION` with `KIND` BTRANS | as `#TRANS`; a removed row |
| `#KSUMMA` | 10 | the parse's `checksum` | CRC-32 over the records between the two `#KSUMMA`; an opening one with no closing one is "truncated" |
| `#ADRESS`, `#PROSA`, `#TAXAR`, `#OMFATTN`, `#PBUDGET` | 11 | counted in `not_read`, not put in a table | `#ADRESS` names a contact person (personal data); `#PBUDGET` is a budget, not a balance |

### 1.2 Characters, quoting and braces (4B 5.4-5.10)

- **Characters.** 4B 5.8 and `#FORMAT` say the file is IBM PC 8-bit extended ASCII, codepage 437. The parser decodes
  every file as codepage 437. When the bytes also read as UTF-8 (a file saved by another tool), the parse notes it,
  because å, ä and ö then come out wrong; a UTF-8 byte order mark is noted and skipped.
- **Lines.** A record ends at a line feed; a carriage return before it is allowed; empty lines are skipped.
- **Fields.** One or more spaces or tabs separate fields. A field in quotation marks may hold spaces. A quotation mark
  inside a field has a backslash before it; 4B says nothing of a backslash before anything else, so it is kept as it
  is. A quotation mark that is not closed makes the line a problem.
- **Braces.** A voucher's rows stand between a `{` and a `}`, each on a line of its own, after the `#VER`. An object
  list is a field in braces on the record's own line: `{}` and `{ }` are empty, and the list holds pairs of a dimension
  number and an object number. Braces inside quotation marks are text.
- **Amounts and dates.** A point before at most two decimals, a minus sign before the amount and no plus sign; dates
  YYYYMMDD. Anything else is a problem with its line.
- **Unknown records.** 4B 7.1 says a reader is to let a label it does not know be. The parser lists every such record
  with its line number in `unknown` and skips it; a known record whose fields do not follow the format is listed in
  `problems` with its line number and skipped. Fields after the last one a record defines are allowed (7.3). The parse
  never stops on a bad line.

## 2. The tables and their keys

| Table | Key | From |
|---|---|---|
| `SIE_COMPANY` | `COMPANY_ID` (the organisation number) | `#FNAMN`, `#ORGNR` and the identification records |
| `SIE_YEAR` | `COMPANY_ID`, `YEAR_NO` | `#RAR` |
| `SIE_ACCOUNT` | `COMPANY_ID`, `ACCOUNT_NO` | `#KONTO`, `#KTYP`, `#ENHET` |
| `SIE_ACCOUNT_SRU` | `COMPANY_ID`, `ACCOUNT_NO`, `SRU_CODE` | `#SRU` |
| `SIE_DIMENSION` | `COMPANY_ID`, `DIM_NO` | `#DIM`, `#UNDERDIM` |
| `SIE_OBJECT` | `COMPANY_ID`, `DIM_NO`, `OBJECT_NO` | `#OBJEKT` |
| `SIE_BALANCE` | `COMPANY_ID`, `KIND`, `YEAR_NO`, `ACCOUNT_NO` | `#IB`, `#UB`, `#RES` |
| `SIE_PERIOD_BALANCE` | `COMPANY_ID`, `YEAR_NO`, `PERIOD`, `ACCOUNT_NO` | `#PSALDO` without an object |
| `SIE_OBJECT_BALANCE` | `COMPANY_ID`, `KIND`, `YEAR_NO`, `PERIOD`, `ACCOUNT_NO`, `DIM_NO`, `OBJECT_NO` | `#OIB`, `#OUB`, `#PSALDO` with an object |
| `SIE_VOUCHER` | `COMPANY_ID`, `YEAR_NO`, `SERIES`, `VOUCHER_NO` | `#VER` |
| `SIE_TRANSACTION` | the voucher's key and `ROW_NO` | `#TRANS`, `#RTRANS`, `#BTRANS` |
| `SIE_TRANSACTION_OBJECT` | the row's key and `DIM_NO` | a row's object list |

- `COMPANY_ID` is the organisation number as `#ORGNR` writes it, with `/` and the acquisition number when there is one
  (4B: one person can run several firms under one number). A file without `#ORGNR` is keyed `FILE:<file name>`.
- `YEAR_NO` is relative to the file: 0 is the current year of the export. A voucher's `YEAR_NO` is the `#RAR` year whose
  dates hold the voucher date (none: empty, and the parse says so). Two files of one company from different years both
  use 0; the merge says so, and the repeated keys are counted, not removed.
- An account belongs to one company. One account number can carry another name and meaning in another company, so
  accounts are keyed by company and number and **never linked across companies**; a group chart needs the customer's
  own mapping.
- The links follow the pack rules of the other packs (many-to-one onto the target's key): every table to its company,
  balances and vouchers to their year, balances and rows to their account, objects to their dimension, rows to their
  voucher, a row's objects to the row and to the object. A sub-object is written by its own code in a row's object
  list (8.23) but by the joined codes in `#OBJEKT` (8.12), so that link is counted on the rows, not assumed.

**Sum only the rows that count.** An `#RTRANS` is followed by an identical `#TRANS` for older readers; the pair counts
once (`COUNTS` true on the `#RTRANS`, false on its copy). A `#BTRANS` is a removed row and never counts. An `#RTRANS`
without its copy still counts and is a problem with its line.

## 3. The checks: the ledger against itself (rules L1-L6)

The draft's checks are counts over the file's own numbers, per account and period, never against another system's
lines (the ledger is reconciled with a subledger only by sums per account and period). `sie_parse.checks` and
`sie4.findings` give:

- **L1** a voucher whose counting rows do not sum to zero (4B #TRANS 4: a voucher is to balance);
- **L2** per company, year with vouchers and account: the opening balance plus the counting transactions is the closing
  balance (balance sheet accounts) or the result (profit and loss accounts). A balance the file leaves out is zero
  (4B 5.17). Which kind an account is comes from its balances (`#IB`/`#UB` or `#RES`), else `#KTYP`, else the BAS first
  digit (1-2 balance sheet, 3-8 profit and loss), as 4B #KTYP says to assume the BAS standard;
- **L3** one account number named differently in two companies;
- **L4** a record the parser does not know, or one that does not follow the format, with its file and line;
- **L5** an organisation number that is missing, not six digits, a hyphen and four digits, or whose check digit fails.
  The check digit is round IDCHK1's (`fabric_backend.id_checks.se_orgnr_valid`, [ID-CHECKS.md](ID-CHECKS.md)), which
  `sie4.orgnr_check` calls. A sound check digit says the number is well formed, not that it exists;
- **L6** a key that repeats, and two files of one company.

### The file against the ledger it came from (rule L7, round E2E1)

L1-L6 cannot see a voucher the export left out whole: the file still balances. `sie_ledger.compare(tables, ledger)` sums
the counting transactions per account in the file and in the ledger (Business Central's `G_L_ENTRY` by default; name the
columns for another ledger) and gives **L7**: the accounts whose sums differ, with both sums, and the vouchers that are
on one side only or have another amount. `sie_ledger.compare_sql` is the same as a query. Nothing is changed.

`validate_plan` runs it (round REPAMT1) with `KRUSGRAPH_SIE4` on, over a plan that holds both sides: the file's landed
tables (`SIE_TRANSACTION`, `SIE_YEAR`) and Business Central's G/L Entry (`G_L_ENTRY`, recognised by its columns). The
answer's `sie_and_ledger` says per company and financial year whether they agree, and otherwise the accounts with both
sums (the ten largest differences) and the first ten voucher numbers on one side only or with another amount. These are
sums and voucher numbers, where the rest of `validate_plan` answers with counts alone.

- Only ledger rows inside the SIE financial year are read (`SIE_YEAR`'s dates).
- One company in the file and one in the ledger are compared as they are. With several, a company is paired by the same
  name on both sides (the export's `COMPANY` column); a company that cannot be paired is said to be not compared.
- When no voucher number is on both sides, the two number their vouchers differently, and only the accounts are compared.
- A ledger of another system is not recognised yet: call `sie_ledger.compare` with its column names.

## 4. The demo

`sie4.demo()` reads two synthetic files in codepage 437: Alpha AB (`012000-0005`) and Beta AB (`012000-0013`). The names
are invented; the organisation numbers are invented, start with 0 and end with a correct Luhn check digit. The planted
traps and what the checks find:

| Trap | Where | Found by |
|---|---|---|
| An unbalanced voucher | Alpha AB, voucher A 3: 500.00 against -450.00 | L1: 1 of 7 vouchers, sum 50.00 |
| A closing balance that does not match | Beta AB, account 1930: opens 50000.00, moves +1000.00, the file closes it at 51100.00 | L2: 1 of 10 accounts, difference -100.00 |
| One account number, two names | 1930 is Företagskonto in Alpha AB and Bankkonto in Beta AB | L3: 1 account (of 3 in both companies) |
| An unknown record type | `#XKONTO` on line 36 of Alpha AB's file | L4: skipped and listed with its line |

The demo also carries a quotation mark inside a quoted name, an object list with two dimensions, a reserved dimension
used without a declaration, an `#RTRANS` and a `#BTRANS`, an `#ADRESS` (counted, not read) and CRLF line ends.

## 5. Personal data

For a sole trader (`#FTYP E`) the organisation number is the owner's personal identity number (general knowledge, not
read in this round): `SIE_COMPANY.ORGNR` is marked P4, and so is `COMPANY_ID`, which repeats it in every table. Object names under
dimension 7 (employee) are people's names, and customers and suppliers (8, 9) can be people: `SIE_OBJECT.NAME` is
marked P1. The `SIGN` columns name the person or process that wrote a voucher or row, and the `TEXT` columns are free
text that can name one: P1. `#ADRESS` names a contact person and is not read. `sample_rows` masks the marked columns as
for any pack, and drafted queries and views leave them out. `COMPANY_ID` is in every key: a drafted query joins and
groups on it and does not return it; a gold view keeps it where it is the view's key or join column, and says so, like
any key column that is personal data.

## 6. Next steps (not built)

- **The organisation number as M1 against other systems.** Not offered to `cross_match` in this round: `#ORGNR` names
  the company that keeps the books, not one of its customers, so a match against another system's customer master
  would say "this company is a customer there", which holds only for companies within one group. The clean pairing is
  with an ERP's own company table, or with a register as a reference (round REG1), after IDCHK1's check digit. It needs
  a decision on which tables count as "company master".
- **Version 4C.** Read the 2025-08-06 specification and compare it with 4B before a pilot.
- **Handing over the notebook.** A tool or a file that gives the customer `sie4.notebook_draft()`'s source.
- **Years.** Key years by `START_DATE` when a customer loads several years of one company.
