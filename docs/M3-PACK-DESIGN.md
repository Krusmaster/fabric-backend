# Infor M3 tables in Fabric: design of an `m3` knowledge pack

Round XSYS1, 21 December 2026. **Design only: no code, no pack file and no behaviour changed in this round.** This is
the M3 part of [XSYS1-DESIGN.md](XSYS1-DESIGN.md), which also covers Salesforce and the links across systems.

'Infor' and 'M3' are used here only as the names of the product whose tables the design describes. Krusgraph is
independent and not affiliated with Infor or Microsoft. Nothing here comes from an M3 installation, a tenant or a
customer.

**Read this first: almost nothing on this page was checked against a source.** Infor's documentation could not be
reached from the session that wrote this (only Microsoft Learn and SAP's public sites were reachable), and Microsoft
Learn does not describe M3's tables. Every M3 table name, column name, key and behaviour below is **from general
knowledge, unverified in this round**, unless a line says otherwise. The table in
[Sources and what was checked](#sources-and-what-was-checked) lists each claim. A pack is not written from this page:
it is written when the claims have been read on Infor's public documentation, or read from metadata a customer's own
system exports, and then counted on rows by `validate_plan`.

## 1. What the repository has today

| Piece | Where | What it does |
| --- | --- | --- |
| The M3 customer master as one of six customer masters | `fabric_backend/cross_match.py`, `MASTERS` | `OCUSMA` with key `CONO` + `CUNO`, the number `CUNO`, the name `CUNM`, `OOHEAD` as its fact and `OOLINE` as its lines. Used to find the same customer in another system by rules M0 to M2 and to build the shared Customer ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)). `VRNO` is read as a VAT id (`IDENTIFIERS`). |
| Three synthetic M3 tables | `fabric_backend/multi_system_demo.py`, schema `m3` | `OCUSMA` (`CONO`, `CUNO`, `CUNM`, `VRNO`, `CSCD`), `OOHEAD` (`CONO`, `ORNO`, `CUNO`, `ORDT`), `OOLINE` (`CONO`, `ORNO`, `PONR`, `ITNO`, `ORQT`, `SAPR`, `LNAM`), columns written without the two-letter table prefix. Made-up rows. |
| No pack | `fabric_backend/packs/` has `sap`, `salesforce`, `dynamics365`, `younium_salesforce` | An M3 schema is planned by the general rules only. |

What the general rules find on M3-shaped names, measured in this round on the three synthetic tables above
(`infer.plan` on the `m3` schema of `multi_system_demo.sqlite`): **0 keys and 0 relationships; all three tables are
reported as keyless.** The names say nothing a rule can read: `CUNO` is not `customer_id`, `OOHEAD` is not `orders`,
and every key is composite and starts with the company. This is the case a pack exists for, as with SAP.

**With the rows counted (rounds CK1 and DEMO2).** XSYS1 also tried the row profile (`profile=True`) and saw the same
answer, but that run counted nothing: it used `multi_system_demo.sqlite` with the `m3` schema alone, where every
counting statement failed (`no such table: m3.m3.OCUSMA`, the one-schema helper kept the `m3.` in the table names;
found in CK1). Measured again in round DEMO2 (21 December 2026), after the helper was fixed: `plan_backend` and
`validate_plan` on the `m3` schema alone, row profile on, give 3 keys (all K6, counted unique: `OCUSMA` 49 rows,
`OOHEAD` 68, `OOLINE` 146), 1 link (R6, `OOLINE` -> `OOHEAD`, 146 of 146 rows hold), 1 link proposed and not applied
(`OOHEAD` -> `OCUSMA`, 65 of 68 orders match) and 0 keyless tables; the row profile ran 15 counting statements
(`infer.plan` over the helper) and none failed. validate_plan: 3 of 3 keys and 1 of 1 link hold. Before the fix the
same run gave 0 keys, 0 links and 3 keyless tables, with all 3 of its counting statements failed
(`tests/test_demo2_one_schema.py`). The `m3` schema alone and the four-schema demo give the same M3 keys and links.
On the four-schema demo, as Check plans it, K6 already keyed `OOLINE` by its first three columns
(`CONO` + `ORNO` + `PONR`) and left `OCUSMA` and `OOHEAD` keyless: the demo's `CUNO` and `ORNO` are unique alone (one
number series over both companies), K6 takes a unique column only when it is named like an identifier or is the
table's first column, and a column unique alone stops the leading-column combination. Since CK1, K6 reads a leading
company column (`CONO`, and `DATAAREAID` for Dynamics 365 Finance and Operations) as it reads SAP's client column
`MANDT`: when it leads the table, is never NULL and repeats in the rows, it is part of the key. The demo then gets
`OCUSMA` `CONO` + `CUNO`, `OOHEAD` `CONO` + `ORNO` and `OOLINE` `CONO` + `ORNO` + `PONR` (all K6, counted unique and
never NULL), R6 links `OOLINE` `CONO` + `ORNO` to `OOHEAD`, and `OOHEAD` `CONO` + `CUNO` to `OCUSMA` is proposed, not
applied (3 of 68 orders point at a customer that is gone, planted). On real M3 rows, where order numbers repeat across
companies, the leading-column rule gives `CONO` + `ORNO` with or without CK1. Every one is a candidate a person accepts
in Check. This is not a pack: no table is named, nothing comes from a name alone, and the names-only plan above stays
at 0 keys. A pack would still declare the keys, the links the rows cannot show (`FACI`, `WHLO`, the two roles of
`FSLEDG`) and the traps.

## 2. The tables a pack would declare

All names in this section are from general knowledge, unverified in this round. Keys are written with the column
names without the table prefix (section 3 explains the prefix).

### Organisation and master data

| Table | What it holds | Key a pack would declare | Columns that matter |
| --- | --- | --- | --- |
| `CMNCMP` | companies | `CONO` | company name |
| `CMNDIV` | divisions of a company (the legal units in finance) | `CONO`, `DIVI` | local currency `LOCD`, country |
| `CFACIL` | facilities | `CONO`, `FACI` | `DIVI` (the division the facility belongs to) |
| `MITWHL` | warehouses | `CONO`, `WHLO` | `FACI` |
| `OCUSMA` | customers | `CONO`, `CUNO` | `CUNM` name, `CSCD` country, `CUCD` currency, `VRNO` VAT registration number, `CORG` organisation number, `PYNO` payer, `SMCD` salesperson, `CUCL` customer group, `CUTP` customer type, `STAT` |
| `OCUSAD` | customer addresses | `CONO`, `CUNO`, `ADRT`, `ADID` | address type and id |
| `CIDMAS` | suppliers | `CONO`, `SUNO` | `SUNM` name, `CSCD` country, `VRNO`, `CORG` |
| `CIDVEN` | a supplier's purchasing and finance settings | `CONO`, `SUNO` | currency, payment terms, supplier group |
| `MITMAS` | items | `CONO`, `ITNO` | `ITDS` description, `ITGR` item group, `ITTY` item type, `UNMS` basic unit, `PRGP` product group, `BUAR` business area, `STAT` |
| `MITFAC` | an item in a facility | `CONO`, `FACI`, `ITNO` | costing values (average price, standard cost) |
| `MITBAL` | an item in a warehouse | `CONO`, `WHLO`, `ITNO` | planning settings and the stock balances of the warehouse |
| `MITPOP` | alias numbers of an item (EAN, a customer's or a supplier's item number) | `CONO`, alias category, alias qualifier, `ITNO`, alias number and more | `POPN` the alias |
| `CSYTAB` | the general code table: item groups, customer groups, salespersons, terms and many more | `CONO`, `DIVI`, `STCO` (which code), `STKY` (the code), language | the text of the code |
| `CCURRA` | exchange rates | `CONO`, `DIVI`, currency, rate type, from date | the rate |

### Order to cash

| Table | What it holds | Key | Links a pack would declare |
| --- | --- | --- | --- |
| `OOHEAD` | customer order header | `CONO`, `ORNO` | `CONO`+`CUNO` → `OCUSMA`; `FACI` → `CFACIL`; `WHLO` → `MITWHL`. Also `ORTP` order type, `ORDT` order date, `CUCD` currency, `CUOR` the customer's own order number, `ORSL` and `ORST` lowest and highest status |
| `OOLINE` | customer order line | `CONO`, `ORNO`, `PONR`, `POSX` | `CONO`+`ORNO` → `OOHEAD`; `CONO`+`ITNO` → `MITMAS`; `CONO`+`WHLO` → `MITWHL`. `ORQT` ordered quantity, `SAPR` sales price, `LNAM` line amount, `DWDT` requested and `CODT` confirmed delivery date, `ORST` status |
| `ODHEAD` | a delivery of a customer order, as invoiced | `CONO`, `ORNO`, `WHLO`, `DLIX`, `TEPY` | → `OOHEAD`; the invoice number and year |
| `ODLINE` | delivery line | `CONO`, `ORNO`, `PONR`, `POSX`, `DLIX`, `WHLO`, `TEPY` | → `ODHEAD`; → `OOLINE`. Delivered and invoiced quantity, price, cost |
| `MHDISH`, `MHDISL` | delivery header and lines of the warehouse (outbound and inbound) | `CONO`, `INOU`, `DLIX` (+ the order reference on the line) | the actual shipping dates; `RIDN` names the order by order category (see traps) |
| `OINVOH`, `OINVOL` | customer invoice header and line | to be read from the documentation | → `OCUSMA` (customer and payer) |
| `OSBSTD` | sales statistics, one row per invoiced order line | long: company, order, line, delivery, invoice and more | `CUNO` → `OCUSMA`, `ITNO` → `MITMAS`, the order line. Invoiced quantity, sales amount, cost amounts: **the table a margin product is built on** |
| `FSLEDG` | accounts receivable ledger | `CONO`, `DIVI`, `YEA4`, `JRNO`, `JSNO` | `CUNO` and `PYNO` → `OCUSMA` (two roles); invoice number `CINO`, invoice year, invoice and due dates, amount in foreign and local currency, a transaction code that tells an invoice from a payment |

### Procure to pay

| Table | What it holds | Key | Links |
| --- | --- | --- | --- |
| `MPHEAD` | purchase order header | `CONO`, `PUNO` | `CONO`+`SUNO` → `CIDMAS`; facility, order date, currency |
| `MPLINE` | purchase order line | `CONO`, `PUNO`, `PNLI`, `PNLS` | → `MPHEAD`; `CONO`+`ITNO` → `MITMAS`; `WHLO` → `MITWHL`; ordered quantity, purchase price, planned dates |
| `MPLIND` | transactions of a purchase order line (receipt, inspection, put-away) | the line plus a sequence | → `MPLINE`; the received quantity and date: the goods receipt |
| `FGRECL` | goods received and invoice matching | to be read | → `MPLINE`; the bridge from receipt to supplier invoice |
| `FPLEDG` | accounts payable ledger | `CONO`, `DIVI`, `YEA4`, `JRNO`, `JSNO` | `SUNO` → `CIDMAS`; supplier invoice number `SINO`, invoice year, dates, amounts |

### Inventory

| Table | What it holds | Key | Links |
| --- | --- | --- | --- |
| `MITBAL` | stock per item and warehouse, now | `CONO`, `WHLO`, `ITNO` | → `MITMAS`, → `MITWHL`; on-hand, allocated, reserved |
| `MITLOC` | stock per location, lot and container, now | `CONO`, `WHLO`, `ITNO`, `WHSL`, `BANO`, `CAMU`, `REPN` | → `MITBAL` |
| `MITTRA` | stock transactions, one row per movement | `CONO`, `WHLO`, `ITNO`, date, time and a sequence | → `MITMAS`, → `MITWHL`; `TTYP` transaction type, `TRQT` quantity with sign, `RIDN` the order behind the movement |

### Finance

| Table | What it holds | Key | Links |
| --- | --- | --- | --- |
| `FGLEDG` | general ledger transactions | `CONO`, `DIVI`, `YEA4`, `JRNO`, `JSNO` | `CONO`+`DIVI` → `CMNDIV`; `AIT1` to `AIT7` the seven accounting dimensions; accounting date, voucher series and number, amount in local and foreign currency |
| `FCHACC` | accounting identities: the accounts and the values of the other six dimensions | `CONO`, `DIVI`, `AITP` (which dimension, 1 to 7), `AITM` | `FGLEDG.AIT1` → `FCHACC` where `AITP` = 1 (the account), `AIT2` where `AITP` = 2, and so on |

Manufacturing (`MWOHED`, `MWOMAT`, `MWOOPE` for manufacturing orders; `MPDHED`, `MPDMAT`, `MPDOPE` for product
structures) is left for a later module: the first data products do not need it.

### Corrections to the list in the question

The round was asked to confirm or correct: `OCUSMA`, `MITMAS`, `OOHEAD`/`OOLINE`, `CIDMAS`, `MPHEAD`/`MPLINE`,
`MITBAL`/`MITTRA`, `FSLEDG`/`FPLEDG`. From general knowledge the list is right as far as it goes, with these additions
that change what can be built:

- `OSBSTD` (and `ODHEAD`/`ODLINE`) is where invoiced sales and cost meet. Margin from `OOLINE` alone is ordered
  value, not invoiced value.
- `MITBAL` is a balance as of now, not a history. Stock over time comes from `MITTRA` or from snapshots the landing
  keeps.
- `FGLEDG` and `FCHACC` are needed for anything called finance; `FSLEDG` and `FPLEDG` are the sub-ledgers.
- `CMNDIV`, `CFACIL` and `MITWHL` are the organisation the other tables point at; without them a model has no company,
  division or warehouse dimension.
- `MITFAC` holds the cost per facility. An item has no single cost in `MITMAS`.
- `CSYTAB` holds the texts of most codes.

None of this could be confirmed on an allowed source in this round.

## 3. What is special about M3, and what the pack format needs for it

Each of these would be a trap in the pack, with the check that shows it on rows where one exists. All from general
knowledge, unverified in this round.

| Trap | What it is | What a pack would do | Check |
| --- | --- | --- | --- |
| `m3_company_in_every_key` | Every table's key starts with the company `CONO`, as SAP's starts with the client. One database can hold several companies; a join on `ORNO` alone pairs an order of one company with a line of another. | `client_column: "CONO"` in each module, as the SAP modules have `client_column: "MANDT"`. Keys and relationships always carry it. | `referential_integrity`, `cardinality` |
| `m3_division` | Finance tables also carry the division `DIVI`. Some tables hold rows with a blank division that apply to the whole company (code tables, some settings). | `DIVI` in the keys of the ledger tables; a relationship from a table with a division to a code table with a blank one is listed with a `condition` and not applied. | `manual` until seen on rows |
| `m3_column_prefix` | In the database every column carries a two-letter prefix that belongs to its table: the customer number is `OKCUNO` in `OCUSMA` and `OACUNO` in `OOHEAD`. A landing may keep the prefix or drop it. The same field therefore has a different column name in every table, or the same name in all of them, depending on how it arrived. | A new optional field per table, `column_prefix` (`"OK"` for `OCUSMA`), and the loader compares a column with and without it. This is the same idea as `prefixed_names.py`, which already reads SAP's `VBAK~KUNNR` as `KUNNR`. The plan says which form it found. | unit test on both forms |
| `m3_dates_as_numbers` | Dates are stored as eight-digit numbers (`20261221`), and an empty date is `0`. | Named per table under `delta` and in the trap, so that the silver draft converts them and treats 0 as empty. | `manual` |
| `m3_status_pairs` | An order header carries the lowest and the highest status of its lines (`ORSL`, `ORST`); the line carries its own. Status is a two-digit code whose meaning is by convention (reserved, allocated, picked, delivered, invoiced). | Described; no status dimension is invented. The texts are not in a table a pack can name with certainty. | `manual` |
| `m3_payer_and_customer` | A receivable belongs to the payer (`PYNO`), who can differ from the ordering customer (`CUNO`). Both point at `OCUSMA`. | `CUNO` → `OCUSMA` applied; `PYNO` → `OCUSMA` listed with `role: payer`, not applied, so the model has one path. As `Opportunity.ContactId`, a second path, in the Salesforce pack. | `referential_integrity` for both |
| `m3_item_levels` | An item exists at four levels: item (`MITMAS`), facility (`MITFAC`, cost), warehouse (`MITBAL`, stock) and location (`MITLOC`). A stock value is quantity at warehouse level times cost at facility level. | The levels as `level` on each table; a note that the cost join goes through the warehouse's facility. | `amount_level` for the balances |
| `m3_balance_is_now` | `MITBAL` and `MITLOC` are the balance now. Summing them over a date dimension is meaningless; history is `MITTRA`. | A new value `snapshot` for a table's `level` on the balance tables (the catalog already has the role; the pack schema's levels do not); `MITTRA` as the movement. | `manual` |
| `m3_order_reference_by_category` | `MITTRA.RIDN` (and the same field on delivery lines) names an order number whose table depends on the transaction or order category: a customer order, a purchase order, a manufacturing order, a distribution order. | One listed relationship per target with a `condition`, none applied. As `WhatId` in the Salesforce pack. | `referential_integrity` under the condition |
| `m3_general_code_table` | `CSYTAB` holds many unrelated code lists in one table, told apart by `STCO`. A plain join on the code multiplies rows. | Relationships into it carry a `where` (`STCO = 'ITGR'`), which the pack format already has. | `cardinality` |
| `m3_two_currencies` | Amounts exist in the order's or invoice's currency and in the division's local currency. Summing foreign-currency amounts across currencies gives a number without meaning. | `currency_columns` per amount, as in the SAP pack; local-currency amounts named as such. | `amount_level`, CURRENCY-AND-UNITS.md |
| `m3_landing_versions` | A cloud landing that keeps every change of a row (a version or variation number and a deleted flag per row) shows each key several times until the newest version is selected. | A landing-evidence rule in the manner of round DV1 (`sap_pack.landing_evidence`): the system columns are recognised, never proposed as keys, and the plan says the tables need a "newest version, not deleted" step before a key can hold. The column names are to be read from a real landing. | key check: duplicates |
| `m3_extension_fields` | Customer-specific fields live in extension tables and in user-defined fields of the standard tables. | Out of the pack: nothing customer-specific belongs in one. The general rules and the person's decisions cover them. | none |

So the pack format needs **two** small additions, `column_prefix` per table and the level `snapshot`, and the engine
one landing rule. Everything else (`client_column`, `condition`, `where`, `role`, `apply: false`, `amounts`,
`currency_columns`, `delta`, `common_name`) is already in `packs/pack.schema.json`. No M3 table name is an ordinary word, so no table needs `common_name`.

## 4. How M3 data reaches Fabric

A pack reads table and column names and never connects to anything ([PACKS.md](PACKS.md), "What a pack is, and is
not"). How the rows arrive decides the names it sees, so it matters here.

**What Microsoft Learn says (read 21 December 2026):**

- The Fabric Data Factory connector overview lists no connector named for Infor or M3 (`fabric/data-factory/connector-overview`,
  ms.date 2026-10-30; the nearest names are an IBM Informix and an InformationGrid connector, which are other
  products). The Power Query connector list has none either (`power-query/connectors/`, ms.date 2026-10-08).
- The mirroring overview's list of sources has no Infor source; it has SQL Server and open mirroring
  (`fabric/mirroring/overview`, ms.date 2026-11-19).
- The generic routes Learn documents, any of which an M3 landing could use:

| Route on Learn | What the page says | Page (ms.date) |
| --- | --- | --- |
| Mirroring SQL Server | SQL Server 2016 to 2022 on premises, on an Azure VM or in another cloud, through Change Data Capture and a data gateway; SQL Server 2025 on premises through Azure Arc | `fabric/mirroring/sql-server` (2025-11-05) |
| ODBC connector | Dataflow Gen2 as a source; pipeline copy and lookup; Copy job with full load and append; through an on-premises data gateway | `fabric/data-factory/connector-odbc-overview` (2026-03-03) |
| IBM Db2 connector | Dataflow Gen2, pipeline copy and lookup, Copy job full load, as a source, through an on-premises data gateway | `fabric/data-factory/connector-ibm-db2-database-overview` (2025-08-12) |
| REST connector | pipeline copy activity, source and destination | `fabric/data-factory/connector-rest-overview` (2025-07-01) |
| Amazon S3 connector | pipeline copy; Copy job with full load, incremental load, append and override | `fabric/data-factory/connector-amazon-s3-overview` (2026-11-04) |
| OneLake shortcuts | to Amazon S3, S3-compatible storage, ADLS Gen2, Google Cloud Storage and more; a shortcut in the Tables section is read as a table when the target is in Delta format | `fabric/onelake/onelake-shortcuts` (2026-11-05) |
| Open mirroring | a third-party tool or the customer's own program writes Parquet or delimited files into a landing zone; `_metadata.json` names the `keyColumns`; a `__rowMarker__` column says insert, update or delete | `fabric/mirroring/open-mirroring-landing-zone-format` (2025-09-09) |
| Copy job | full copy, incremental copy by a watermark column (a date, a datetime, an integer) or by change data capture where the connector has it; append, merge by key, overwrite | `fabric/data-factory/what-is-copy-job` (2026-09-17) |

**What is general knowledge about the M3 side (unverified in this round):**

- A cloud M3 replicates its tables into the vendor's own data lake, which is read through a SQL query service with a
  JDBC driver, through an API for the stored objects, or through the vendor's replication to a database or storage
  the customer names. Whether the storage itself can be reached by a OneLake shortcut is not known to us.
- An M3 on premises keeps its tables in a relational database (SQL Server, or Db2 on IBM i). There the SQL Server
  mirroring or the ODBC and Db2 connectors above read the tables directly, with the prefixed column names.
- Several third-party extraction tools exist. What they name the tables and columns is theirs.

**What it means for the design:** the pack must read `OKCUNO` and `CUNO` alike, must not depend on a schema or
lakehouse name, and must expect version columns. Which route a given installation uses is a question for the first
pilot, not something to assume. Where M3's change date and time columns exist (a change date `LMDT`, an entry date
`RGDT` and a timestamp `LMTS`, from general knowledge), they are what a watermark-based Copy job would use; a pack
names them under `delta`, as the SAP pack does, so that the source plan (`source_plan.py`) can propose a load type.

**Metadata the customer's own system ships (layer 2).** The repository already prefers what a system declares over
what a pack says: SAP's CSN (`csn.py`), SAP's data dictionary (`ddic.py`), Dataverse's `$metadata`
(`dataverse_meta.py`). M3 has table and field metadata of its own, and the vendor's data lake has a catalog of object
schemas (general knowledge). A reader for an exported file of that kind would give keys and field texts for the
customer's own tables, extension fields included, as declared candidates that `validate_plan` counts. It is the
cleaner route to a pack whose claims are read rather than remembered, and it is listed as an open question.

## 5. Data products on M3

Mapped to the catalog of [DATA-PRODUCT-CATALOG.md](DATA-PRODUCT-CATALOG.md) (`data_products/catalog.yaml`), which is
how the coverage answer of `data_product_match.py` would speak about an M3 schema once a pack maps its tables:

| Catalog product | M3 tables (role) | Expected coverage | Note |
| --- | --- | --- | --- |
| Customer | `OCUSMA` (master), `OCUSAD` (extension) | full | |
| Supplier | `CIDMAS` (master), `CIDVEN` (extension) | full | |
| Product or material | `MITMAS` (master), `MITFAC`, `MITBAL` (extension) | full | |
| Organisation and company | `CMNCMP`, `CMNDIV`, `CFACIL`, `MITWHL` | full | |
| Sales order | `OOHEAD` (header), `OOLINE` (line) | full | |
| Delivery | `ODHEAD`/`ODLINE` or `MHDISH`/`MHDISL` | full, once it is decided which pair is the delivery | two candidates; a person or the first real landing decides |
| Customer invoice | `OINVOH`/`OINVOL`, or `OSBSTD` as the line | partial until the invoice tables are read | |
| Receivables and payables | `FSLEDG`, `FPLEDG` | full | invoice and payment rows in one table, told apart by a code |
| Payment | rows of `FSLEDG`/`FPLEDG` of a payment kind | partial (no header), as for SAP | |
| Purchase order | `MPHEAD`, `MPLINE` | full | |
| Goods receipt | `MPLIND` | partial (no header) | |
| Supplier invoice | `FPLEDG`, `FGRECL` | partial | |
| Inventory movement and stock | `MITTRA` (movement), `MITBAL`, `MITLOC` (snapshot) | full | the catalog product no SAP module covers today |
| General ledger journal entry | `FGLEDG` | full | |
| Chart of accounts | `FCHACC` where `AITP` = 1 | full | |
| Cost centre | `FCHACC` for the dimension the installation uses for it | partial | which of the seven dimensions is a cost centre is the customer's choice |
| Currency and exchange rate | `CCURRA` | full | |

The processes a first M3 pack would then cover, and the questions each answers:

| Process | Products in it | Questions |
| --- | --- | --- |
| **Order to cash** | customer, product, sales order, delivery, invoice, open item | ordered, delivered and invoiced value per customer, item and month; order backlog (ordered, not delivered); receivables past due per payer |
| **Delivery precision** | sales order line, delivery | share of order lines delivered on or before the confirmed date, and against the requested date; per warehouse, customer and item group |
| **Margin** | `OSBSTD` with customer and product | invoiced sales, cost and margin per customer, item group, facility and month. The cost columns of `OSBSTD` are the cost at invoicing; this is the product most M3 users would ask for first |
| **Procure to pay** | supplier, product, purchase order, goods receipt, supplier invoice, open item | spend per supplier and item group; ordered against received; supplier delivery precision; payables due |
| **Inventory** | product, organisation, stock, movements | stock quantity and value per warehouse and item group; turnover rate; items without movement; coverage against open order lines |
| **Record to report** | organisation, chart of accounts, journal entry, currency | balances per account and dimension per period and division |

For each, the engine's existing drafts apply once the plan exists: gold views per product, the semantic model with
header and line amounts at their own level, the ontology, the data agent's questions. Nothing new is needed in the
generators for the single-system case except composite keys, which round n226 (`combined_keys.py`) already carries.

## 6. What a later round would build

| Round | What | Files | Tests | Size |
| --- | --- | --- | --- | --- |
| M3-0 | **Read the sources.** From a session that can open Infor's public documentation, or from a metadata export, check every row of the table below and correct this page. Nothing is built before this. | this page | none | S |
| M3-1 | The pack's first two modules: `master_data` and `order_to_cash`, with `client_column: "CONO"`; `column_prefix` and the level `snapshot` in the pack schema and the loader; the manifest | `packs/m3/master_data.json`, `packs/m3/order_to_cash.json`, `packs/m3/manifest.yaml`, `packs/pack.schema.json`, `sap_pack.py` (`_norm`, `match`), `pack_manifest.py` if the manifest carries the prefix | `tests/test_m3_pack.py` (both column forms, the company in every key, the payer role not applied, `match_any` picks `m3`), `tests/test_pack_manifest.py` (already runs for every pack), `tests/test_sap_pack.py` (`problems` empty) | M |
| M3-2 | A synthetic fixture with planted traps and a known answer; the benchmark set and the corpus | `fabric_backend/m3_demo.py` (deterministic, with `EXPECTED`), `examples/benchmark/facit.json`, `tests/f2_corpus.py`, `tests/golden/engine_m3_demo.json`, `docs/M3.md` | golden answers; the facit against the manifest | M |
| M3-3 | `procure_to_pay`, `inventory` and `finance` modules; the catalog mapping, so the coverage matrix gets an M3 column | `packs/m3/*.json`, `data_products/mapping.yaml`, `docs/DATA-PRODUCT-CATALOG.md` (generated matrix) | `tests/test_dp1_data_product_catalog.py`, `tests/test_dp2_product_match.py` goldens | M |
| M3-4 | Landing evidence for a versioned landing; the "newest version" step in the silver draft | `sap_pack.landing_evidence`, `silver.py` | in the manner of `tests/test_dv1_dataverse_landing_pack.py` | S |
| M3-5 | A reader for exported M3 metadata as declared candidates (layer 2) | `fabric_backend/m3_meta.py`, as `dataverse_meta.py` | fixture file written by hand from the documented format | M, and only if the format is public |
| M3-6 | A first run on a real landing with `validate_plan`, recorded per relationship with `sap_pack.verification(..., pack="m3")` | `docs/LIVE-TEST-M3.md` | none (a recorded run) | S, needs a system that may be described without naming a company |

`cross_match.MASTERS` already holds `OCUSMA`; with a pack, its entry and the pack's must say the same thing, and a test
should keep them equal (today the entry stands alone).

## 7. Open questions

1. Which landing does the first M3 pilot use: the vendor's data lake through its query service, a replication to a
   database or storage, an on-premises database, or a third-party tool? It decides the column form and whether rows
   arrive versioned.
2. Cloud or on premises first? The Swedish installed base has both.
3. May a session open Infor's public documentation, or does the pack start from a metadata export a customer
   provides (with nothing of theirs kept in the pack)?
4. Which pair is "the delivery" for the catalog: the invoiced delivery (`ODHEAD`/`ODLINE`) or the warehouse's
   (`MHDISH`/`MHDISL`)?
5. Is manufacturing (orders, product structures) wanted in the first pack, or after order to cash, purchasing and
   stock?
6. Finance: is the general ledger in scope from the start? It adds the seven-dimension question, which is a person's
   decision per installation.

## Sources and what was checked

**Read on Microsoft Learn, 21 December 2026** (path under `learn.microsoft.com/en-us/`, with the page's ms.date):

| Claim | Page | ms.date |
| --- | --- | --- |
| No connector named for Infor or M3 among Fabric Data Factory's connectors | `fabric/data-factory/connector-overview` | 2026-10-30 |
| None among the Power Query connectors | `power-query/connectors/` | 2026-10-08 |
| Mirroring sources: SQL Server and open mirroring among them, no Infor source | `fabric/mirroring/overview` | 2026-11-19 |
| SQL Server mirroring: versions, Change Data Capture, gateway | `fabric/mirroring/sql-server` | 2025-11-05 |
| ODBC connector capabilities | `fabric/data-factory/connector-odbc-overview` | 2026-03-03 |
| IBM Db2 connector capabilities | `fabric/data-factory/connector-ibm-db2-database-overview` | 2025-08-12 |
| REST connector capabilities | `fabric/data-factory/connector-rest-overview` | 2025-07-01 |
| Amazon S3 connector capabilities | `fabric/data-factory/connector-amazon-s3-overview` | 2026-11-04 |
| Shortcut types; Delta in the Tables section read as a table | `fabric/onelake/onelake-shortcuts` | 2026-11-05 |
| Open mirroring landing zone: `keyColumns`, `__rowMarker__`, Parquet or delimited text | `fabric/mirroring/open-mirroring-landing-zone-format` | 2025-09-09 |
| Copy job: full and incremental copy, watermark columns, append, merge, overwrite | `fabric/data-factory/what-is-copy-job` | 2026-09-17 |

**From general knowledge, unverified in this round** (Infor's documentation was not reachable; nothing below was
checked on any page or any row):

| Claim | Status | How to check |
| --- | --- | --- |
| `OCUSMA` is the customer master and `CUNO` the customer number | seen in search results for Infor's documentation in round MLC (2 December 2026), pages not opened; not re-checked here | Infor's documentation |
| `CONO` starts every key; `DIVI` in the finance tables | from general knowledge, unverified in this round | documentation; a key check on rows |
| The two-letter column prefix per table (`OK` for `OCUSMA`, `OA` for `OOHEAD`, `OB` for `OOLINE`, `MM` for `MITMAS`) | from general knowledge, unverified in this round | a landing's column list |
| `MITMAS`, `MITFAC`, `MITBAL`, `MITLOC`, `MITTRA`, `MITWHL`, `MITPOP` and their keys | from general knowledge, unverified in this round | documentation or metadata export |
| `OOHEAD`, `OOLINE` and their keys and columns (`ORNO`, `PONR`, `POSX`, `ORDT`, `ORQT`, `SAPR`, `LNAM`, `CUOR`, `ORSL`, `ORST`, `DWDT`, `CODT`) | from general knowledge, unverified in this round | as above |
| `ODHEAD`, `ODLINE`, `MHDISH`, `MHDISL`, `OINVOH`, `OINVOL`, `OSBSTD` and what each holds | from general knowledge, unverified in this round; the invoice tables' keys not known to us | as above |
| `CIDMAS`, `CIDVEN`, `MPHEAD`, `MPLINE`, `MPLIND`, `FGRECL` and their keys (`SUNO`, `PUNO`, `PNLI`, `PNLS`) | from general knowledge, unverified in this round | as above |
| `FSLEDG`, `FPLEDG`, `FGLEDG`, `FCHACC`, `CCURRA` and the key `CONO`, `DIVI`, `YEA4`, `JRNO`, `JSNO`; the seven dimensions `AIT1` to `AIT7` | from general knowledge, unverified in this round | as above |
| `CMNCMP`, `CMNDIV`, `CFACIL`, `CSYTAB` and their keys | from general knowledge, unverified in this round | as above |
| `OCUSAD` (customer addresses) and its key; the further columns of `OCUSMA` (`CUNM`, `CSCD`, `CUCD`, `CUCL`, `CUTP`, `STAT`) | from general knowledge, unverified in this round | as above |
| `OCUSMA.VRNO` is the VAT registration number, `CORG` the organisation number, `PYNO` the payer, `SMCD` the salesperson | from general knowledge, unverified in this round | as above |
| Dates as eight-digit numbers with 0 for empty; the change columns `LMDT`, `RGDT`, `LMTS` | from general knowledge, unverified in this round | a landing's rows |
| Status pairs on the order header; the meaning of the status codes | from general knowledge, unverified in this round | documentation |
| A cloud landing keeps versions of a row with a deleted flag | from general knowledge, unverified in this round | a landing's column list |
| How a cloud M3 exposes its data (query service with JDBC, object API, replication) and which databases an on-premises M3 runs on | from general knowledge, unverified in this round | Infor's documentation; the pilot |
| Every table in "Manufacturing" above | from general knowledge, unverified in this round | as above |
