# Inference quality

How well `plan()` recovers declared primary and foreign keys from table and column names alone, measured on seven
openly available example databases and four synthetic naming fixtures. The ground truth is the keys the official DDL
declares (for the synthetic fixtures: the keys their names were written to express); sources and licences are in
`tests/fixtures/schemas/README.md`. The benchmark is `tests/test_inference_quality.py`, which asserts these exact
numbers, so a rule change has to update this page.

Method: each schema is loaded with columns and types only, as a lakehouse SQL analytics endpoint presents it
(no keys, no foreign keys), and `plan()` runs without `keys` or `confirmed`.

- **Keys hit:** tables whose inferred key is exactly the declared primary key. **Wrong:** a key was inferred but
  differs from the declared one. **Missed:** no key inferred.
- **Rels hit:** declared foreign keys (source table, columns, target table) that were inferred. **Missed:** declared
  but not inferred. **Wrong:** inferred but not declared. A "wrong" relationship is not always a bad join (see the
  notes), but it is one the DDL does not back.

## Results, 26 October 2026 (unit test, no live workspace)

| Schema | Tables | Keys declared | Keys hit | Keys wrong | Keys missed | FKs declared | Rels hit | Rels missed | Rels wrong | Ambiguous |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| northwind | 13 | 13 | 11 | 0 | 2 | 13 | 10 | 3 | 0 | 0 |
| chinook | 11 | 11 | 11 | 0 | 0 | 11 | 9 | 2 | 0 | 0 |
| tpch | 8 | 8 | 8 | 0 | 0 | 8 | 8 | 0 | 2 | 0 |
| adventureworks | 71 | 71 | 48 | 4 | 19 | 90 | 67 | 23 | 17 | 0 |
| sakila | 16 | 16 | 15 | 0 | 1 | 22 | 22 | 0 | 1 | 0 |
| wideworldimporters | 33 | 31 | 30 | 0 | 1 | 98 | 65 | 33 | 0 | 0 |
| wideworldimportersdw | 14 | 13 | 8 | 5 | 0 | 29 | 26 | 3 | 0 | 0 |
| nordic_sv (synthetic) | 6 | 6 | 6 | 0 | 0 | 6 | 6 | 0 | 0 | 0 |
| nordic_de (synthetic) | 5 | 5 | 5 | 0 | 0 | 5 | 4 | 1 | 0 | 0 |
| dw_names (synthetic) | 4 | 4 | 4 | 0 | 0 | 3 | 3 | 0 | 0 | 0 |
| app_names (synthetic) | 7 | 7 | 7 | 0 | 0 | 8 | 6 | 2 | 0 | 0 |

The AdventureWorks row is the one of round LINK1 (22 December 2026; below); until then it was 47 / 4 / 20 keys and
62 found, 28 missed, 17 wrong links. Every other row is as on 26 October.

The synthetic shop schema (`fabric_backend/seed.py`) is unchanged: 7 tables, 6 with keys, 6 relationships, `audit_log`
keyless, `orders.ship_to_id` unlinked, no ambiguity; every field name of an existing API stays the same.

## GUID keys and GUID references (round GUID2, 24 December 2026)

Behind the operator switch `KRUSGRAPH_GUID2`, off by default; off, every plan is what it was before, byte for byte
(`tests/test_guid2_keys.py` plans every corpus of `tests/f2_corpus.py` both ways). On a synthetic trap corpus
(`tests/corpus/traps_corpus.py`) rule K2 keyed `customers` by `customer_no`, which is unique but is not the key, so
`orders.customer_guid → customers` was neither planned nor suggested. With the switch on, a column holds a GUID when its
type is `uniqueidentifier`, `uuid` or `guid`, or its last name word is `guid` or `uuid`, and these named steps run
(`fabric_backend/guid_keys.py`, reported on `plan.guid_keys`):

| Step | Rule | What it does |
| --- | --- | --- |
| K2 GUID key | K2 | A GUID column named after its own table with `guid` or `uuid` (`customer_guid` in `customers`), or named `guid` or `uuid` alone, is a key candidate beside the K2 names. A table no other name keys is keyed by it |
| K2 GUID tie-break | K2 | A table with a K2 key (`customer_no`) and a GUID key candidate (`customer_guid`): the GUID column becomes the key when columns of other tables point at it by name (`orders.customer_guid`) and none points at the K2 column by name (the R1 or R2 shape). Otherwise the K2 column stays the key. The other one is the table's alternate key (`plan.guid_keys["alternate"]`) |
| (the key's own name) | R2 | Once the GUID column is the key, `orders.customer_guid` is the same name as the key: R2, unchanged |
| R1 GUID | R1 | A GUID column named after another table with `guid` or `uuid` (`orders.customer_uuid`) points at that table's GUID key (R1), or at its alternate GUID key as an extended relationship of kind `unique` (`plan.extended`), since everything built from `plan.relationships` joins on the target's key. Both types GUID or text when both are known. Two tables: ambiguous, not applied |

`suggest_relationships` also offers a column against an alternate GUID key with the switch on. A GUID column that is
not named after its table (AdventureWorks' `rowguid`) is never a key candidate, so no corpus but the trap corpus plans
differently; the numbers off and on are in [SCORES.md](SCORES.md). A key or link from these steps is overruled like any
other, with `keys` or `confirmed`.

## A table's own row number (round FIX6, 29 December 2026)

A bare `id` or `no` was already read as a table's own number: two tables with an `id` each count from 1, so equal numbers
say nothing. `rowid` was not. In Dolibarr-shaped tables, where every table's key is called `rowid`, the row profile (R6)
found that the numbers of a small table all exist in a larger one and linked the two. It is a correction of R6, R2 and R4,
with no switch and no new rule.

| Name of the column | What happens | Example |
| --- | --- | --- |
| `rowid`, `rowno`, `rownum`, `rownr`, `rownumber`, `recid`, `recno`, `recnum`, `pk`, `autoid`, `autonumber`, also with `_` | as a bare `id`: never a link to a column of the same name, nor proposed as one | `llx_societe.rowid` next to `llx_facture.rowid` |
| `oid`, `uid`, `sysid`, `systemid`, `objectid`, `hsobjectid`, `recordid`, `entryid`, when both are whole-number keys | never linked, listed in `plan.proposed` with the count and the question whether the tables are one thing | `bricks.oid` next to `songs.oid` |
| the same names as text, or in a column that is not its table's key | as before: one id can follow a row from table to table, and `posts.uid` is a reference | ServiceNow's `sys_id` in `incident` and `task` |

The keys are as before: `rowid` is still each table's key when the rows are counted. A reference named after the table
(`fk_facture`, `customer_id`) is read as before. Tests: `tests/test_fix6_row_numbers.py`.

## A weak name that fits the column's own table (round LINKR1, 28 December 2026)

R4 looked for the other tables a role or an abbreviation fits, and left the column's own table out before it counted
them. One of two fits then looked like the only one: in NetSuite-shaped tables, `transaction.tranid` (the number of the
document) became a link to `transactionline`, and the count found 3 of 3 rows pointing at nothing. The own table now
counts as one of the tables the name fits. It is a correction of R4, with no switch and no new rule.

| The name also fits the column's own table, and … | What R4 does | Example |
| --- | --- | --- |
| the own table is named after the other one | links, as before | `customer_orders.cust_id` → `customers`; `transactionline.tranid` → `transaction` |
| every other table is named after the own table | no link: the column is the table's own number. The row profile (R6) gives that name no weight either | `transaction.tranid` next to `transactionline`; `shipment.shipid` next to `shipment_line` |
| neither | ambiguous, with the own table among the candidates; the rows (R6) can still decide between the others | `products.prod_id` next to `producers`; `orders.original_order_id` next to `order_header` |

R1, R2, the synonym table and the table's name without a suffix are as before. Two links in the same tables are still not
found by name. `transaction.entity` names no table. `transactionline.transaction` is a table's whole name, but the key it would
point at is called `id`: such a column can hold the document's number or its name instead, and only the rows or a person
can say. `unlinked_references` lists it, and with rows `plan.proposed` holds both links with their counts, ready to confirm.
Tests: `tests/test_linkr1_own_table.py`.

## A column named after the table, and a key named after the last word (round LINK1, 22 December 2026)

An independent audit found that a column without a reference suffix was missed silently: on /check, `invoices.Customer`
next to `customers.CustomerNo` gave no link, the orphan planted in it was not found, and the page still said "Enough to
start" (with `customer_id` it found both). Two shapes were added to the existing rules, so the name rules are still K0–K5,
R0–R4 (the rule ranges the site quotes stay true); each is named in `infer.RULES` and in the module docstring, and a
relationship it makes says so in its note. Pinned in `tests/test_link1_unnamed_links.py` on synthetic schemas.

| Shape | Rule | What it links | What it never links |
| --- | --- | --- | --- |
| **Table name**: the column is B's name alone or B plus `number`, singular or plural, any case (`Customer`, `customers`, `CustomerNumber`) | R4 | B when B's single key is named after B (`CustomerNo`, `CustomerID`, `CustomerCode`, `CustomerNumber`) and the two types are of the same kind (whole numbers, text, guid). The note: "named after customers without a key suffix, and customers is keyed by CustomerNo, the same kind of type: by name only until the rows are counted (validate_plan)" | Another kind of type: Northwind's `Customers.Region` (text, the region's name) does not point at `Region` keyed by `RegionID` (int); AdventureWorks' `SalesOrderHeader.PurchaseOrderNumber` (the alias type `OrderNumber`) does not point at `PurchaseOrderHeader`. A date or an alias type is never compared as equal. A key not named after B (`id`). Two tables that both answer (`customers` and `dim_customer`): ambiguous, nothing picked. A columns list without types is not compared, and the note says so |
| `<table>_number` as a key | K2 | `customers.CustomerNumber` when no other K2 name fits | A table with `id` or `CustomerID` keeps that key |
| **Last word**: a table name of two or more words keyed by a column named after its last word with a key suffix | K2 | `SalesTerritory.TerritoryID`; the `TerritoryID` columns elsewhere then point at it by R2 | When a table is named after that word (`territories`) or after the words before it (`order_items.item_id`: `orders` is a table), when the column is a line number (`order_lines.line_no`), or when more than one column fits |
| A table that another table names by one column (`Store.SalesPersonID` for `SalesPerson`) is not a junction | K4 | nothing new: it keeps `SalesPerson` from being keyed by its two leading references once `TerritoryID` became one | |

Measured with the rules before and after on the same fixtures (`tests/test_inference_quality.py`, names only):

| Schema | Keys hit / wrong / missed before → after | Rels hit / missed / wrong before → after |
| --- | --- | --- |
| adventureworks | 47 / 4 / 20 → 48 / 4 / 19 | 62 / 28 / 17 → 67 / 23 / 17 |
| northwind, chinook, tpch, sakila, wideworldimporters, wideworldimportersdw, nordic_sv, nordic_de, dw_names, app_names | unchanged | unchanged |

What moved on AdventureWorks, each one: `SalesTerritory` is keyed by `TerritoryID` (right), and the five declared links
`Customer`, `SalesOrderHeader`, `SalesPerson`, `SalesTerritoryHistory` and `StateProvince`.`TerritoryID` →
`SalesTerritory` are found (R2). Nothing new is wrong: `SalesPerson` (`BusinessEntityID`, `TerritoryID`) now starts
with two reference columns, but `Store.SalesPersonID` and `SalesOrderHeader.SalesPersonID` name it, so it is not read as
a junction (K4) and stays without a key, as before. The history-key suggestion of
`SalesTerritoryHistory` names `TerritoryID + StartDate` instead of `BusinessEntityID + StartDate` (both are part of the
declared key; validate_plan counts either). The table-name shape adds nothing on these fixtures: every column there
that is named after a table is of another type than the table's key.

With the row profile (`docs/SCORES.md`, synthetic rows) AdventureWorks is unchanged at 62 / 6 / 3 keys and 87 found, 6
wrong links: what the names now give, the profile found before. The shop, the SAP-shaped samples, the Nordic-ERP-like,
Business-Central-like, Dynamics 365 and Salesforce corpora are unchanged by names, before and after; so are the plans (keys,
links, notes, ambiguous, proposed) of all seven examples of /check, compared before and after; the shop's golden answer
(`tests/golden/demo.json`) changes only in its verdict, AdventureWorks' (`tests/golden/engine_adventureworks.json`) by
the links above, and every golden data dictionary by the longer K2 and R4 rule texts it quotes.

**"Enough to start" now needs the links.** /check and the local demo said "Enough to start" whenever two tables and
one relationship were there. Now (`demo_app.verdict`) it is shown only when every table is linked to another and no
column that looks like a reference is left unlinked or ambiguous (`graphs.unlinked_references`: a reference suffix and
a name that resembles a table with a single key, a name that is a table's name, or a link in `plan.proposed`).
Otherwise the headline is "We need your knowledge about" and says what is not linked, for example on the shop sample:
"7 tables and 6 relationships so far, with rows to count, but not everything is linked: 1 column(s) that look like
references not linked (orders.ship_to_id)." The item under it names the candidate suggest_relationships counted, as a
candidate for the person to decide on, never as a link: "orders.ship_to_id (addresses?; candidate from the values:
addresses.address_id, 60 of 60 rows with a value found, for you to decide)". On the examples of /check: the shop
(`orders.ship_to_id`), SAP (`sap_vbfa`, `sap_adrc`, `sap_adr6` linked to no table), Salesforce + ERP
(`Account.ERP_Customer_No__c`) and the SAP-shaped order-to-invoice sample (`ZSD_KAM_ASSIGN`) now say what is open; billing,
manufacturing and purchase-to-pay still say "Enough to start".

## Star schemas and landing words (round NAMES1, 18 December 2026; synthetic schemas)

A ten-table lakehouse got a key on every table and no relationship. The cases are pinned in `tests/test_names1_rules.py`
on synthetic schemas with invented names; nothing here was measured on customer data.

| Change | Rule | Before → after on the synthetic schema |
| --- | --- | --- |
| `dimension_` is a kind word like `dim_` | K2, R1, R4 | A star in the shape of Microsoft's public lakehouse tutorial (`dimension_city`, `dimension_customer`, `dimension_date`, `dimension_employee`, `dimension_stock_item`, `fact_sale`; `CustomerKey` or `Customer Key`): 1 → 6 keys, 0 → 6 relationships, `fact_sale` a fact table with a gold view |
| A date table (`date`, `dates`, `calendar`) without a key column by name is keyed by its column `Date` when it has a date type | K2 | `InvoiceDateKey` and `DeliveryDateKey` point at `dimension_date` (R4: a role before the table's name) |
| A leading word every table name shares, or all but one from four tables up, is not part of a table's name (`bronze_`, `src_`, `saleslt_`); not a kind word, and not when it is itself what a table holds (`order` next to `orders`). Reported on `plan.name_prefix`, in the summary and on each relationship's note | K2, R1, R4 | `saleslt_`-prefixed AdventureWorksLT-like tables: 0 → 8 keys, 0 → 9 relationships (the same plan as under a `SalesLT` schema); `bronze_`/`src_` tables keyed by `id`: 0 → 3 relationships |

Unchanged, and pinned: a column two tables answer to stays ambiguous (`CustomerKey` with both `dimension_customer` and
`dim_customer`); a source-system id (`WWIInvoiceID`) is not a reference; `SalespersonKey` is not linked to
`dimension_employee`, since no name says so. R1 already links `customer_id` to a table keyed by `customer_key` (the
stem is the table's name), so no change was needed there. A column named only `customer` (no suffix) was not linked by
name, and the row rule R6 does not take it either, because the name is not shaped like an identifier; since round LINK1
(below) R4 links it when the table's key is named after the table and the types are of the same kind.

## The naming rules of 26 October: before and after

Added on 26 October 2026 (commit of that day; the five original fixtures are unchanged to the number, which the test
asserts): a documented synonym table, transliteration, irregular plurals, table-kind prefixes, the `_sk`/`_bk`
suffixes, a suffix tie-break and a suffix guard for the weakest rule. Measured with the old rules and the new ones on the
same fixtures in two separate processes:

| Schema | Tables | Keys hit before → after | Rels hit before → after | Rels wrong before → after |
| --- | --- | --- | --- | --- |
| northwind | 13 | 11/13 → 11/13 | 10/13 → 10/13 | 0 → 0 |
| chinook | 11 | 11/11 → 11/11 | 9/11 → 9/11 | 0 → 0 |
| tpch | 8 | 8/8 → 8/8 | 8/8 → 8/8 | 2 → 2 |
| adventureworks | 71 | 47/71 → 47/71 | 62/90 → 62/90 | 17 → 17 |
| sakila | 16 | 15/16 → 15/16 | 22/22 → 22/22 | 1 → 1 |
| wideworldimporters | 33 | 29/31 → 30/31 | 53/98 → 65/98 | 0 → 0 |
| wideworldimportersdw | 14 | 8/13 → 8/13 | 26/29 → 26/29 | 4 → 0 |
| nordic_sv | 6 | 1/6 → 6/6 | 2/6 → 6/6 | 2 → 0 |
| nordic_de | 5 | 5/5 → 5/5 | 4/5 → 4/5 | 0 → 0 |
| dw_names | 4 | 0/4 → 4/4 | 0/3 → 3/3 | 0 → 0 |
| app_names | 7 | 4/7 → 7/7 | 1/8 → 6/8 | 0 → 0 |

What each change does (all in `fabric_backend/infer.py`, each with a test in `tests/test_infer_rules.py`):

| Change | Rule | What it fixed |
| --- | --- | --- |
| **The synonym table** `SYNONYMS`: a word as it appears in a name → the English singular the rest of the names use. Abbreviations (`cust`, `prod`, `ord`, `emp`, `inv`, `acct`, `addr`, `cat`, `dept`, `supp`, `vend`, `whs`, `mgr`, …), Swedish (`kund`/`kunder`, `artikel`/`artiklar`, `ordrar`, `faktura`/`fakturor`, `leverantör`/`leverantörer`, `avdelning`, `lager`, …) and German (`kunde`/`kunden`, `bestellung`/`bestellungen`, `rechnung`, `lieferant`, `mitarbeiter`, `abteilung`, …) business words, singular and plural. Used only when the literal name finds nothing; every such match is listed under `plan.synonyms` and on the relationship's `note` ("through the synonym table: kund -> customer"), and the summary counts them | K2, R4 | `KundNr` keys `Kunder`, `Kunde_ID` in `Bestellungen` points at `Kunden`, `CustId` → `tbl_customers`, `CatId` → `categories`; nordic_sv 1 → 6 keys and 2 → 6 relationships, app_names 4 → 7 keys and 1 → 6 relationships |
| Transliteration before matching (`å ä ö ü ß é ø æ` → `a a o u ss e o ae`) | all | `LeverantörID` and `Leverantörer` compare as the same word |
| Irregular English plurals (`people` → `person`, `children`, `men`, `women`, `indices`, `criteria`, …) | K2, R1 | WideWorldImporters: `People.PersonID` becomes the key, and the twelve `…PersonID` columns (`ContactPersonID`, `SalespersonPersonID`, `PrimaryContactPersonID`, …) point at `People`: 53 → 65 relationships |
| A leading kind word is not part of the table's name: `dim_`, `fact_`, `tbl_`, `stg_`, `vw_`, `ref_`, `lkp_` | K2, R1, R4 | `dim_customer` is keyed by `customer_sk` and `fact_sales.customer_sk` points at it; `tbl_orders` answers to `order` |
| `_sk` and `_bk` as key suffixes next to `_id`, `_key`, `_code`, `_nr`, `_no` | K2, R1 | dw_names 0 → 4 keys, 0 → 3 relationships |
| Swedish and German line words (`rad`, `radnr`, `zeile`, `zeilennr`, `posnr`) | K5 | `Orderrader` gets `OrderNr + Radnr` |
| Suffix tie-break: when two tables answer to a name, the one whose key carries the column's suffix wins | R1, R4 | `customer_sk` next to both `dim_customer` (`customer_sk`) and `customers` (`customer_id`) is no longer ambiguous |
| The weakest rule never crosses suffixes: a `…ID` column does not point at a table keyed by `… Key` | R4 | WideWorldImportersDW: `WWI Purchase Order ID` and `WWI Stock Item Transaction ID` (source-system ids) no longer point at the `Order` and `Transaction` fact tables: 4 → 0 wrong |
| Abbreviated keys are not taken when the stem is another table's name through the synonym table | K2 | `Orderrader` is not keyed by `OrderNr` because `order` names `Ordrar` |
| An abbreviation that the synonym table resolves but that is also a prefix of another table stays ambiguous | R4 | `prod_id` with both `products` and `producers` is reported, not guessed |

## What was added earlier (25 October)

| Change | Rule | What it fixed |
| --- | --- | --- |
| A prefix shared by every column of a table is not part of the name (`N_NATIONKEY` in NATION reads as `nationkey`) | K2, R1–R4 | TPC-H: 0 → 8 keys, 0 → 8 relationships |
| `<table>_code` counts like `<table>_id` | K2, R1 | AdventureWorks `Currency`, `CountryRegion`, `UnitMeasure` and the columns that point at them |
| `<X>Header` / `<X>_hdr` also answers to `<X>` | K2, R1 | `SalesOrderHeader.SalesOrderID`, `PurchaseOrderHeader.PurchaseOrderID` and their detail tables |
| Abbreviations of four letters or more (`cust_key` → customer), never when the abbreviation is another table's name | K2, R4 | TPC-H `O_CUSTKEY`, `L_SUPPKEY`; `PS_PARTKEY` stays a reference to PART |
| A role before the target's name (`manager_staff_id` → staff, `ShipToAddressID` → Address), on a word boundary | R4 | Sakila 20 → 22 relationships; AdventureWorks bill-to/ship-to addresses, from/to currencies, size/weight unit measures |
| Junction key: the leading run of two or more reference columns, not for history tables | K4 | `film_actor`, `PlaylistTrack`, `Order Details`, `PARTSUPP`, `EmployeeTerritories`, nine AdventureWorks bridge tables |
| Line key: header reference plus a line-number column | K5 | `LINEITEM` (`L_ORDERKEY` + `L_LINENUMBER`), shop `order_items` |
| R3 compares names after prefix stripping | R3 | `LINEITEM (L_PARTKEY, L_SUPPKEY) → PARTSUPP`, `SalesOrderDetail (SpecialOfferID, ProductID) → SpecialOfferProduct` |

## R5: code and role columns, checked against the rows (round n62, 30 October 2026)

The name rules above run on names alone, and the numbers on this page are theirs: R5 needs rows, so it does not run
in `tests/test_inference_quality.py` (no data) and changes none of the figures above. It runs when `plan()` is given
`execute`. The hosted tools give it (since round n87: `plan_backend` and every tool that builds on its plan, over the
call's open connection); `/check` plans by names alone.

| Rule | Text (from `fabric_backend/infer.py`, `RULES["R5"]`) |
| --- | --- |
| R5 | checked against the rows: a code column `<stem>_code` / `<stem>_no` / `<stem>_key` where a table with the same stem (singular/plural, snake/camel) has the key `code`/`no`/`key`, or a role name (`ship_to_id`, `created_by`, `approved_by`) whose role word says what the table holds; planned only when every value is in that table's key, the type family is the same, there are two or more distinct values and one table qualifies, otherwise proposed with the reason |

- The stem may follow other words and a Salesforce `__c` is dropped: `ERP_Customer_No__c` → `customers.customer_no`.
- A target with no key gets `code`/`no`/`key` as its key (rule R5) only if that column is unique and never NULL in
  the rows: `countries.code`, `currencies.code`.
- Role words are the ones `suggest_relationships` uses (`graphs.ROLE_WORDS`: ship/bill/deliver… → an address table;
  created/approved/owner/manager… → users, employees, staff, persons).
- Not planned, and listed under `plan.proposed` with the reason: a value outside the key ("3 of 9 value(s) … are not
  in currencies.code"), another type family, one distinct value, a target column that is not unique, or two tables
  that both fit (`created_by` with both `users` and `employees` holding the values). `code` and `name` in two unrelated
  tables are never compared with each other.
- Tests: `tests/test_infer_r5.py`. Effect on the comparison benchmark: `examples/benchmark/README.md`.

## What is still missed, and why

- **Columns that name a role but not the table** (`Orders.ShipVia`, `Employees.ReportsTo`, `Customer.SupportRepId`,
  `Document.Owner`, `BillOfMaterials.ComponentID`, WideWorldImporters' thirty `LastEditedBy` columns and
  `Picker Key` / `Salesperson Key` in the warehouse, `VorgesetzterID`, `ManagerId`, `AcctMgrId`): nothing in the name
  says which table. `confirmed=[...]` is the way to add them; `suggest_relationships` finds them from the data, and
  R5 links those whose role word names what the target holds when the rows are given and support it.
- **Self-references** (`Orders.BackorderOrderID → Orders`, `Customers.BillToCustomerID → Customers`,
  `employees.ManagerId → employees`): by default a table is never linked to itself by name; a self-join is a `confirmed`
  entry. `KRUSGRAPH_LINK_CHECK` reads `ParentId`, `ManagerId` and a role before the key's own name.
- **Subtype chains** (AdventureWorks `Person`, `Employee`, `SalesPerson`, `Vendor`, `Store` are all keyed by
  `BusinessEntityID`): no column is named after the table, so these tables get no key, and every `BusinessEntityID`
  column points at `BusinessEntity` rather than the nearest subtype the DDL declares. That accounts for 12 of the
  17 "wrong" AdventureWorks relationships; the join is still valid, the target is the root of the chain. Give
  `keys={"Person": ["BusinessEntityID"], ...}` to get the declared picture.
- **Composite keys with a partition column** (WideWorldImportersDW `Fact.Sale`: `Sale Key + Invoice Date Key`, and
  the four other fact tables): the surrogate alone is inferred and is unique on its own; counted as "wrong" here.
- **History tables** keyed by a reference plus a date (`ProductCostHistory`, `EmployeePayHistory`,
  `SalesTerritoryHistory`): not guessed; `plan_backend` suggests `reference + start_date` under `suggested_keys`
  where a start column exists, and `validate_plan` checks the suggestion for uniqueness.
- **Keys named after something else** (`CustomerDemographics.CustomerTypeID`, `TransactionHistory.TransactionID`,
  `Document.DocumentNode`, `StockItemHoldings.StockItemID`): not inferred. Since round LINK1 a key named after the last
  word of the table's name (`SalesTerritory.TerritoryID`) is, but only when no table is named after that word or the
  words before it, so `order_items` (`item_id`, next to `orders`) is not mis-keyed.
- **Composite primary keys that include a surrogate** (`SalesOrderDetail`: `SalesOrderID + SalesOrderDetailID`): the
  rules take the `<table>ID` column alone, which is unique on its own. Counted as "wrong" here.
- **A part of a compound word** (`StockItems.OuterPackageID` → `PackageTypes`): `package` is a prefix of
  `packagetype`, not a word of it; not matched.
- **`WorkOrderRouting`**: `WorkOrderID + OperationSequence` is inferred (K5); the declared key also has `ProductID`.
  Its inferred `ProductID + LocationID → ProductInventory` (R3) is a plausible but undeclared link.
- **TPC-H's two "wrong" relationships** (`L_PARTKEY → PART`, `L_SUPPKEY → SUPPLIER`) are foreign keys in the
  specification's table layouts but not in `dss.ri`; see the fixture README.
- **Sakila's one** (`film_text.film_id → film`) is a one-to-one extension table without a declared foreign key.

The synonym table is a list of assumptions, not knowledge of the schema: `land` means country in both Swedish and
German and is mapped so; a schema that uses `land` for something else gets a wrong suggestion, which the `note` on the
relationship and `plan.synonyms` make visible and `validate_plan` would count against the rows.

## A link by name that the rows contradict (round E2E2, 27 December 2026)

Names propose a link; the rows say whether it can be one. A gold view keeps only the rows whose reference is found, so
one wrong link by name can empty it.

**By default.** A table's own single key is no reference to another table. That held for keys found by name; it now also
holds for a key found in the rows (K6). `PolicyVersions.PolicyKey`, a row number, is no longer linked to `Policies` when
the two columns have different kinds of type or none of its values is there. It is listed under `proposed`. A key whose
values are found stays linked: the table then extends the other.

**With `KRUSGRAPH_LINK_CHECK` on.**

- Each link by R1, R2 or R4 over one column is counted. With two or more distinct values and none in a target that has
  rows, it moves to `proposed` with the kind `not in the rows`; confirm it if the target is only partly loaded. One value
  found keeps the link. Declared, confirmed and pack links are never moved.
- `OrderDateKey` and `ShipDateKey` link to the table whose key is `DateKey` (R4), when the key's name has two words or
  more. `ParentCategoryId` and `ParentId` link to their own table, and so do `ManagerId` and `SupervisorId` in a table of
  people.
- The counts have 40 statements of their own per plan. What they did not reach is in `plan.profile.links_not_counted`.

On the synthetic portal of [EXAMPLE-SECOND-COMPANY.md](EXAMPLE-SECOND-COMPANY.md), 13 links: 9 right, 2 wrong and 4 missed
before; 13 right, 0 wrong and 0 missed after.

## One count: holds, fails, no rows to check, not counted (round BL3, 21 November 2026)

F1 (`docs/FINDINGS-13NOV.md` B5, B6, B10, B14, A4) found one plan giving four different counts of its links, and a
review file that said "Nothing open" when every counting query had failed. `fabric_backend/counts.py` gives the plan's
one count: `counts.summary(plan, validation)` puts every key and link in exactly one of four states, from
`validate_plan`'s answer and nothing else.

| State | Means |
| --- | --- |
| holds | counted, and the rows agree: a key unique in all its rows; a link whose every value is found in a target with a unique key |
| fails | counted, and the rows disagree: duplicates or NULLs in a key; rows pointing at nothing; a target whose key is not unique; a join that repeats rows |
| no rows to check | counted, with nothing to check: an empty table, a link column with no value in any row |
| not counted | not counted in this answer: no check was run, a query failed, the time ran out, `max_items` or the scope left it out, or the check went stale |

Only "holds" passes; the other three are open. "Not counted" is never folded into "holds", and a link to a non-unique
target is never "holds", whatever its own verdict says. The links are the plan's relationships plus the joins the pack
lists with a condition (`plan.extended`), said apart: on the SAP demo, "Keys: 17 of 17 hold. Links: 32 of 34 hold, 1
fails, 1 has no rows to check (24 in the plan, 10 the SAP pack lists with a condition)." The plan's own open questions
(a table without a key, a column that could point at several tables) are counted apart from the checks: on the shop,
"Keys: 6 of 6 hold. Links: 6 of 6 hold. The plan also asks 1 open question."

`review.py` now writes its check totals, each item's check status and its "Needs attention" list from this count, and
keeps the count in the file (`counts`). A check that was not counted is listed with its reason ("3 checks were not
counted: key:customers, ... Why: the counting query failed (PermissionError: ...)"); a check nobody asked for says to run `review_plan` with
`validate=true`; a check with no rows to check is listed too. The report can only say "Nothing open" when every key and
link holds and the plan asks no question (`tests/test_bl3_counts.py` asserts this, and that the count equals what
`evidence_report.report`, `validate_plan`'s summary and the review say on the shop and the SAP demo).

Not yet switched when this was written on 21 November 2026: `validate_plan`'s summary line in `evidence.py`
("32 of 34 relationships hold without orphans"), the check card's own tallies (`mcp_apps_next.check_rows`,
`mcp_apps_words`, `mcp_apps_pictures`, `mcp_apps.py`), the start card's proof tiles (`mcp_apps_start.py`,
`start_flow.py`), `fix_plan.py`'s finding count (B14), and the Model editor's review view (`workload_api.py`).

## The counts decide which relationships are active (round BL51, 23 November 2026)

F1 (`docs/FINDINGS-13NOV.md` B7, `docs/FINDINGS-13NOV-ADDENDUM.md` XA2 and XB1): in the semantic model draft of the
SAP-shaped sample `sap_sd`, the order header was cut off from its items and its customer (`VBAP -> VBAK` and
`VBAK -> KNA1` inactive), and `ZSD_ORDER_EXT -> LIKP`, a guess by R3 that `validate_plan` counts as 301 of 301 rows
pointing at nothing, was active. The active set was a spanning forest ranked by the rule's certainty only: a pack's
link had the same 0.5 as R3, and a forest leaves one link of every cycle out, even where Power BI would not.

When `validate_plan`'s answer (`evidence.validate`) is passed and has counted at least one of the model's links, the
active set follows the counts (`graphs.counted_active_set`, called by `semantic_model.active_set`; the state of each
link is BL3's, from `counts.summary`):

| Rule | What it does |
| --- | --- |
| 1 | A link counted with no match (every row with a value points at nothing) is never active. |
| 2 | Columns that point at several tables are ambiguous. The links the count refuted drop out; one left with matches is the one; two or more with matches: none is active and a person chooses with `confirmed`. A declared or confirmed link of the group is the one. |
| 3a | Evidence: declared or confirmed, then counted with matches (holds, or some rows point at nothing), then not counted or no rows to check. |
| 3b | Origin: declared or confirmed, then a pack or published metadata (SAP pack, CSN), then R1, R2, then R3, R4 and the rest. |
| 3c | Shape: an item's link to its header (the link's columns are part of its own key), then a link to a dimension, then a link between two other tables. |
| 3d | The share of rows with a value that match. |
| 3e | The forest's own tie-breaks: references leaving the source, then names. |

Links are taken in that order, and each is active unless it would let a filter reach a table by a second route (or come
back to where it started). That is Power BI's rule for single-direction relationships, which the draft writes: at most
one active filter path between two tables. Two facts sharing two dimensions (orders and invoices, both on customer and
material) are not ambiguous, and both stay active; a forest would cut one. Each inactive link says which two routes it
would open. The calendar's date relationships follow the same rule in this mode, so orders, deliveries and invoices
each relate to it by their own date and the line tables reach it through their header.

What it gives on the synthetic samples (`tests/test_bl51_active_relationships.py`):

| Sample | Without counts | With counts |
| --- | --- | --- |
| `sap_sd` (plan) | 10 active; `VBAP -> VBAK`, `VBAK -> KNA1` inactive; `ZSD_ORDER_EXT -> LIKP` active | 12 active; header, items, customer and material connected; the two R3 links with 0 of 301 matches never active; date on `VBAK`, `LIKP`, `VBRK` |
| `shop_faults` | `newsletter_signups -> customers` active (0 of 8 rows match) | inactive: "counted with no match: 8 of 8 rows with a value point at nothing in customers" |
| `shop` | all 6 active | the same 6, and the same relationships file byte for byte |

The summary of `semantic_model_draft` and `create_semantic_model` then carries `active_by_counts`: the rule in one
paragraph and, per relationship, whether it is active, the counted state, rows with a value, orphans, matched (counts
only, never a row value) and why; the README has the same table under "What the counts decided". On the silver layer
(n226) the counts are read on the source plan's columns and the entry names them (`counted_columns`).

Unchanged: without counts, or with an answer that counted none of the model's links, the forest by certainty decides
exactly as before, byte for byte. Where the counts agree with the forest, the relationships are written in the same order.

### Follow-ups decided on 23 November 2026 (round BL63)

The founder decided BL51's open questions:

1. **A confirmed link with no match stays inactive, with a warning.** A declared or confirmed link (R0, `confirmed`,
   `decided`) that `validate_plan` counts with no match at all is not made active. It carries a warning in words with the
   counts (`graphs.confirmed_without_match`): in the model's summary (`active_by_counts.confirmed_without_match`, and
   `warning` on its row), in the README under "What the counts decided", in `analyze_schema`'s answer and in
   `validate_plan`'s answer (`confirmed_without_match`). It is warned about even when the link cannot be a relationship of
   the model (on `shop_faults` the customers key is not unique in the rows). Counts only, never a row value.
2. **No threshold.** One matching row is "counted with matches"; the share of matching rows only breaks ties after
   evidence, origin and shape.
3. **The model on gold, `analyze_schema` and `join_path` follow the same counted active set.** The model on the gold
   views (DPM1) counts each gold relationship as the source link it was made from (`gold_model`'s `made_from`: a line
   view's customer column is its header's link to the customer; the summary entry names it as `counted_link`), so on
   `sap_sd` every item view keeps both its customer and its material, where the forest cut one. `graphs.analyze` (behind
   `analyze_schema` and the data dictionary) uses the same active set when it is given counts, and says so in its
   summary. `paths.join_path` with counts marks every step `active` (with `inactive_why`), and its `safest` path goes
   over the active relationships where they connect the two tables (on `sap_sd`, `ZSD_ORDER_EXT` to `LIKP` goes through
   `VBAK` and `KNA1`, not over the R3 guess with 0 of 301 matches); where only an inactive link connects them, it says
   that the model needs USERELATIONSHIP there.

Changed answers with counts (intended, in the golden files): the shop's model on gold (`demo.json`,
`dpm1_shop_model_on_gold.json`: `order_items -> customers` and `orders`' date are active, `addresses -> customers` is
not) and the data dictionary with `validate=true` (`hosted_tools.json`, `local_tools.json`: the summary line and, on
the hosted shop, which link of the one cycle is inactive). Without counts every answer is as before.

Not yet: the hosted `analyze_schema` and `join_path` tools take no counts themselves, so the counted set applies where an
answer of `validate_plan` is passed to the functions (the model, the data dictionary, the demo). R3's several targets:
see the next section.

### R3 with several targets: the counts decide (round E5, 23 November 2026)

R3 links a table to every table whose composite key it holds, so the same columns can point at several tables (XB1:
`ZSD_ORDER_EXT.MANDT+VBELN` holds the key of `VBAK`, `LIKP` and `VBRK`, since VBELN is the document number in all
three). The founder chose option (b): the counts decide, instead of listing every R3 target under `ambiguous`. `ambiguous`
means "not applied", and the plan is left as it was: `plan_backend` still applies every R3 target and lists none of
them as ambiguous, so a plan, a model and every answer without counts are byte for byte as before.

With counts:

- `validate_plan` counts every target of such a group in the same answer. `evidence.check_order` puts a group's keys
  and links next to each other, at the place of its first link, and a `max_items` cut that would fall inside a group
  ends after it (`evidence.r3_groups`). A plan without a group keeps its check order exactly.
- `graphs.r3_targets` applies BL51's rule 2 to each group: exactly one target counted with matches is the one
  (`counts_pick`); every target counted with no match refutes the R3 link (`refuted`, none active); two or more with
  matches are not guessed, and a person chooses with `confirmed` (`person_chooses`, with `candidates`); a declared or
  confirmed link of the group is the one (`declared`); none with matches and some not counted is `not_decided`.
- The decision is in `validate_plan`'s answer (`r3_targets`: the rule and one entry per group, with each target's
  rows with a value, orphans and matched) and in the model summary's `active_by_counts.r3_targets`, with one line per
  group in the README under "What the counts decided". The model's active set already follows the same rule (BL51), so
  the two agree. Counts only, never a row value.

On the synthetic samples (`tests/test_e5_r3_counted_targets.py`):

| Sample | Group | Counted (matched of rows with a value) | Decision |
| --- | --- | --- | --- |
| `sap_sd` | `ZSD_ORDER_EXT.MANDT+VBELN` -> `VBAK`, `LIKP`, `VBRK` | `VBAK` 300 of 301, `LIKP` 0 of 301, `VBRK` 0 of 301 | `counts_pick`: `VBAK`; `LIKP` and `VBRK` refuted |
| `sap_renamed` (corpus) | `order_extension.MANDT+VBELN` -> three headers | as `sap_sd` | the order header, as `sap_sd` |
| `sap_mm` | none: `ZMM_PO_CONF` has two R3 links on different columns (`MANDT+EBELN` -> `EKKO`, `MANDT+EBELN+EBELP` -> `EKPO`) | | not a group |
| `sap_demo`, `shop`, `shop_faults` | none | | nothing added to any answer |

A small synthetic schema in the test covers the other outcomes: one target of three matching (picked), none matching
(refuted), two matching (a person chooses, none active), and a confirmation that settles a group.

## Two paths, same answer? (round GRAPH2b, 24 December 2026)

A semantic model keeps one active path between two tables. When the plan reaches a table two ways, one link is left
inactive (section above). Two kinds of second path look the same in the diagram and mean different things:

- a **shortcut**: `orders.customer_id -> customers` next to `orders.ship_to_id -> addresses.customer_id -> customers`.
  If both lead from an order to the same customer, the direct link repeats the longer path;
- a **role**: `sales.order_date_id` and `sales.ship_date_id`, both to `dates`. They lead to different rows, and each
  link has its own meaning.

With the operator switch `KRUSGRAPH_PATH_AGREEMENT` on (`1` or `true`; off when unset, empty, `0` or `false`, and then
every answer is byte for byte as before), `validate_plan` counts, for each pair of paths, on how many rows the two
lead to the same target row. The count never changes which relationship is active.

### Mathematics

**A link is a relation.** A link $r$ from table $A$ (columns $c_r$) to table $B$ (key $k_B$) is

$$R_r \;=\; \{\, (x, y) \in A \times B \;:\; x[c_r] = y[k_B] \,\}.$$

When $k_B$ is unique, $R_r$ is a partial function $A \rightharpoonup B$: each row has at most one target, and a row with
an empty value, or a value missing in $B$, has none.

**A path is a composition**, read from the left:

$$R_1 \circ R_2 \;=\; \{\, (x, z) \;:\; \exists y \;\; (x, y) \in R_1 \,\wedge\, (y, z) \in R_2 \,\}, \qquad
R_P = R_{r_1} \circ R_{r_2} \circ \dots \circ R_{r_k}.$$

$R_P$ is a partial function when every link is one. Its domain is $D_P = \{\, x \in A : R_P(x) \text{ exists} \,\}$.

**Agreement.** For two paths $P$ and $Q$ from $A$ to $C$:

$$
\begin{aligned}
\text{compared} &= |D_P \cap D_Q|, &\qquad \text{same} &= \big|\{\, x \in D_P \cap D_Q : R_P(x) = R_Q(x) \,\}\big|,\\[2pt]
\text{only\_first} &= |D_P \setminus D_Q|, &\qquad \text{only\_second} &= |D_Q \setminus D_P|,
\end{aligned}
\qquad
\operatorname{agree}(P, Q) \;=\; \frac{\text{same}}{\text{compared}} .
$$

The diagram commutes, $R_P = R_Q$, exactly when $\operatorname{agree} = 1$ and both one-sided counts are 0. The shortcut
is then derived from the longer path: leaving it out is the transitive reduction of the graph, backed by a count
instead of assumed.

**The last hop needs no join.** $R_P(x)$ is fixed by the key value the last link carries, read in the table before
the target: $v_P(x) = \big(R_{r_1} \circ \dots \circ R_{r_{k-1}}\big)(x)\,[c_{r_k}]$. Because $k_C$ is unique,

$$R_P(x) = R_Q(x) \iff v_P(x) = v_Q(x) \quad \text{when both values are in } C .$$

A path of $k$ links costs $k - 1$ joins, and two parallel links cost none. The difference from the strict definition is
rows where $v_P(x) = v_Q(x)$ but the value is missing in $C$; the relationship check already counts those as orphans,
and the answer's `note` says so.

**What "all the same" says about tomorrow.** The count covers the whole table today, not a sample. If future rows are
assumed to look like today's (an assumption, not a fact), zero differences among $n$ compared rows put an upper bound of
about $p_{\max} \approx 3/n$ on the share that differs (95 %, the rule of three: $(1-p)^n = 0.05$). The shop's 60 of
60 does not rule out 5 %. That is why `same` on fewer than `FEW_ROWS` compared rows carries `few_rows`
($3/300 = 1\ \%$, the same line as `mostly_same`).

**Outcomes** (constants in `fabric_backend/path_agreement.py`; a test keeps this text and the code equal):
`MOSTLY = 0.99`, `FEW_ROWS = 300`.

| Outcome | When | In words |
| --- | --- | --- |
| `not_comparable` | compared = 0 | No row has a value on both paths. |
| `same` | same = compared > 0 | The same row on every compared row; `few_rows` when compared < 300. |
| `mostly_same` | same < compared, agree ≥ 0.99 | Nearly always the same; the rows that differ are a finding, never a decision. |
| `differs` | agree < 0.99 | The links mean different things; a role name is suggested. |

Coverage is reported apart (`only_first`, `only_second`) and does not change the outcome.

### Code

| What | Where |
| --- | --- |
| The pairs: directed paths from the many side to the one side, at most `MAX_HOPS = 3` links, no table twice, inner tables apart, at most `MAX_TABLES = 4` tables per pair; self-references, conditional links and `plan.extended` are left out. Order: pairs with a link the active set left inactive, then parallel links, then fewer joins, then all links declared or confirmed, then names | `path_agreement.pairs`, `path_agreement.directed_paths` |
| One counting statement per pair (five sums, no row returned), in the connection's dialect (T-SQL on the SQL analytics endpoint, Spark SQL through `dialects.DATABRICKS`); the parallel pairs of one table share one statement | `path_agreement.sql`, `path_agreement.combined_sql` |
| A join only onto a table whose key this call counted unique with no NULL (`evidence.target_key_unique`), end values of the same kind of type, and the same key columns at the end; otherwise "not counted" with the reason, and no query | `path_agreement.blocked` |
| The outcome | `path_agreement.outcome` |
| At most `MAX_PAIRS = 20` pairs per call (and never more than `max_items`), each statement only while the call's time budget lasts (`budget.py`), three failures in a row stop the rest (`evidence.STOP_AFTER_FAILURES`); only when `resume_from` is 0 | `path_agreement.check` |
| The switch, and where the count is added (`validate_plan`; `semantic_model_draft` and `review_plan` with `validate=true`) | `server._path_agreement_on`, `server._with_path_agreement` |
| The summary form (pairs that are a plain `same` become a count) and the next step for a pair that differs | `path_agreement.digest`, `evidence.summarize`, `evidence.next_steps` |
| The words next to the inactive link (analyze, model), the cycles marked and sorted, the README lines, the review's findings | `path_agreement.annotate`, `path_agreement.mark_cycles`, `path_agreement.readme_lines`, `review.other_checks` |

The statement for the shop's pair, T-SQL:

```sql
SELECT COUNT_BIG(*) AS rows_read,
  SUM(CASE WHEN (s.[customer_id] IS NOT NULL) AND (q1.[customer_id] IS NOT NULL) THEN 1 ELSE 0 END) AS compared,
  SUM(CASE WHEN (s.[customer_id] IS NOT NULL) AND (q1.[customer_id] IS NOT NULL) AND (s.[customer_id] = q1.[customer_id]) THEN 1 ELSE 0 END) AS same,
  SUM(CASE WHEN (s.[customer_id] IS NOT NULL) AND NOT (q1.[customer_id] IS NOT NULL) THEN 1 ELSE 0 END) AS only_first,
  SUM(CASE WHEN NOT (s.[customer_id] IS NOT NULL) AND (q1.[customer_id] IS NOT NULL) THEN 1 ELSE 0 END) AS only_second
FROM [shop].[orders] AS s LEFT JOIN [shop].[addresses] AS q1 ON s.[ship_to_id] = q1.[address_id]
```

Two parallel links read one table and join nothing: `s.[order_date_id] = s.[ship_date_id]`. A composite key compares
every column (`s.[MANDT] = s.[MANDT] AND s.[KUNNR] = s.[KUNRG]`). No row value is ever written into a statement or an
answer.

### Using it: the shop

On the synthetic shop (`fabric_backend/seed.py`, invented rows), with `orders.ship_to_id -> addresses` confirmed and
`KRUSGRAPH_PATH_AGREEMENT=1` on the server, `validate_plan` answers (the `sql` field, given with `detail="full"`, is
left out here; `tests/test_path_agreement.py` counts this example again):

```json
{"path_agreement": {
  "summary": "1 pair of paths counted: 1 same, 0 mostly same, 0 differs; 0 not counted",
  "pairs": [{
    "id": "pair:orders>customers:customer_id|ship_to_id>addresses.customer_id",
    "from": "orders", "to": "customers",
    "first": ["orders.customer_id -> customers (R1)"],
    "second": ["orders.ship_to_id -> addresses (confirmed)", "addresses.customer_id -> customers (R1)"],
    "rows": 60, "compared": 60, "same": 60, "differs": 0, "only_first": 0, "only_second": 0,
    "agreement": 1.0, "outcome": "same", "few_rows": true,
    "inactive": ["addresses.customer_id -> customers"],
    "reads": "On 60 of 60 rows with a value on both paths, orders reaches the same customers row either way. Fewer than 300 rows were compared.",
    "next": "Nothing changes on its own. To make orders.ship_to_id -> addresses.customer_id -> customers active instead, pass confirmed=[{source: addresses, source_cols: [customer_id], target: customers}]; confirmed links rank first in the active set."
  }],
  "not_counted": [],
  "limits": {"pairs_found": 1, "max_pairs": 20, "max_hops": 3, "max_tables": 4},
  "note": "Counts over the whole tables at the moment of the call. Two values that are equal but missing in the target count as the same; the relationship check counts those as orphans."
}}

```

Without the confirmed link the plan finds `orders.ship_to_id -> addresses` itself (rule R5, on the rows), the active
set leaves that link inactive instead, and the count is the same 60 of 60.

What to do with each outcome:

- **`same`**: the inactive link is a shortcut. The model's README says it needs no USERELATIONSHIP and its column can
  be hidden. Whether to switch which path is active is a person's choice (`next` gives the exact `confirmed`): the
  same today is not the same for every future row, and the day an order ships to another customer's address, sales
  per customer would follow the address without a word.
- **`same` with `only_first` or `only_second` above 0**: one path reaches rows the other leaves empty; the README
  suggests a combined column in gold (not built here).
- **`mostly_same`**: look at the rows that differ (`sample_rows`) and record the decision in `review_plan`, which lists
  the pair as a finding.
- **`differs`**: a role, named from the inactive link's column (`ship_to`, `ship_date`). The README writes the two
  ways Learn describes for role-playing dimensions
  ([star schema guidance](https://learn.microsoft.com/en-us/power-bi/guidance/star-schema), "Role-playing dimensions";
  [model relationships](https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-relationships-understand),
  "Make this relationship active"; both read 24 December 2026): a measure with USERELATIONSHIP over the inactive relationship, or a dimension table per
  role when both roles filter one visual. Learn's star schema page offers a Power Query reference or a DAX calculated
  table for that second table, while the
  [Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview) lists "Adding
  multiple tables from the same data source table" as not supported in Power BI Desktop or web modeling; for a Direct
  Lake model the role table would therefore be a gold view of its own. Not built in this round.
- **`not_comparable`** or not counted: nothing is added.

The summary form of `validate_plan` keeps every pair that is not a plain `same` and counts the rest
(`same_left_out`); a pair that differs adds `semantic_model_draft` to `next_steps`. `analyze_schema` gets the same words
only when it is passed counts, which the hosted tool does not do today.

The thresholds 0.99 and 300 and the caps 3, 4 and 20 are choices.

## Large schemas: time and answer size

Measured on 26 October 2026 on synthetic schemas with 300 and 1 000 tables (`tests/test_compact_outputs.py::synth`:
seven subject-area prefixes, twenty nouns, 5–15 columns per table, 30 % of them references), in this sandbox, unit test
only. The answer sizes are the JSON the tools return; "summary" is `detail="summary"`, which `detail="auto"` (the
default) picks above 60 tables.

| Tables | Relationships | `plan()` / `analyze()` time | `list_tables` full → summary | `plan_backend` full → summary | `analyze_schema` full → summary |
| --- | --- | --- | --- | --- | --- |
| 300 | 806 | 0.13 s / 0.5 s | 159 kB → 8 kB | 443 kB → 44 kB | 747 kB → 21 kB |
| 1 000 | 2 644 | 0.44 s / 4.6 s | 515 kB → 28 kB | 1 456 kB → 59 kB (relationships list cut, says so) | 2 889 kB → 43 kB |

What the summary form keeps: the summary line, one line per key (`order_id (K2)`) and per relationship
(`orders.customer_id -> customers [R1]`), ambiguous columns, keyless tables, suggested keys and synonym uses as single
lines; for `analyze_schema` the tables grouped by role, the ten most central tables, the areas by size with their first
tables, counts of cycles, multi-path pairs and active relationships, and the first thirty inactive ones with their
reason. What it drops: GraphQL field names, the Mermaid diagram, the per-table reasons and the full centrality maps.
Every answer is bounded at 60 000 characters: a full answer that is still too large first loses the diagram, then has
its lists cut to the same number of leading items with a `truncated` note that says to narrow with
`tables=["pattern*"]`. The `tables` filter takes names or fnmatch patterns, case-insensitive; the plan is still made
from the whole schema, so relationships into tables outside the filter are kept. The same switches exist on the local
stdio server.

A model draft (`semantic_model_draft`) is files, so a list cannot be cut to fit. When its files pass the limit, the answer
says so in `one_answer` (round LEFT1): the limit in characters, how many tables the model has, a call with `tables` whose
draft fits, and the tables with the most links to start from. The local stdio server has no limit.

Round HARDEN1 (27 December 2026): the rules read each table's names once (`fabric_backend/name_index.py`), so the work
of `plan()` grows with the number of tables, also when many tables have no key (`tests/test_harden1_many_tables.py`
counts calls, not seconds). The keys, links and notes are the same as before.

The 4.6 s of `analyze()` on 1 000 tables is betweenness centrality (one shortest-path tree per table); acceptable under
a tool timeout, and `tables=` does not shorten it (the graph is analysed whole, then filtered).

## Names with control characters are refused (round HARDEN1, 27 December 2026)

A table or column name can hold spaces, quotes, brackets and any letter. A name that holds a line break or another
control character is not used: the column, or the table, is left out where the schema is read, and the rest is planned
and built. A declared key or foreign key on such a column goes with it, and is never shortened to the columns that
remain. The plan's summary says what was left out, and the answer of each tool that read the schema carries
`names_left_out` (`note`, `count` and the first 20 names, the characters written as escapes). Rename the column in the
source, or read it through a view that gives it another name. The code is `fabric_backend/refused_names.py`.

## Bearing tables and links: articulation points, bridges and the fact × dimension matrix (round GRAPH2d, 24 December 2026)

Behind the operator switch `KRUSGRAPH_CRITICAL_TABLES` (off by default; off, `analyze_schema` and `lineage` answer
byte for byte as before). With it on, `analyze_schema` adds a `critical` block, and `lineage` adds
`impact.schema_graph` when it is given a table (a `critical` summary without one). The code is
`fabric_backend/critical.py`; the tests are `tests/test_graph2d_critical.py`. Metadata only: no data queries in
`analyze_schema`; `lineage` makes the same plan as `plan_backend` (R5's counting queries included) when the switch is on.

The question it answers: which tables and which relationships hold the schema together, and what falls apart if one of
them goes (a table dropped, renamed or left out of a model; a relationship that the counts refute).

### 1. The mathematics

Read the plan as an undirected multigraph $G = (V, E)$: the vertices $V$ are the tables, and every relationship is an
edge $\lbrace u, v \rbrace \in E$, read without its direction. Two relationships between the same two tables are two edges (a
*parallel* edge); a self-reference such as `employees.manager_id -> employees` is a *self-loop* $\lbrace v, v \rbrace$, set aside
because it connects nothing new. Let $c(G)$ be the number of connected components of $G$.

**Definitions.**

- An **articulation point** (cut vertex; a *bearing table*) is a vertex $v$ with $c(G - v) > c(G)$.
- A **bridge** (a *bearing link*) is an edge $e$ with $c(G - e) > c(G)$.
- A **biconnected component** (block) is a maximal connected subgraph that has no articulation point of its own. Two
  edges are in the same block exactly when they lie on a common simple cycle, so the blocks partition $E$; a bridge is
  a block with one edge.

**Depth-first search and the low-link function.** Run a depth-first search (DFS) and number the vertices in the order
they are discovered: $d(v) \in \lbrace 0, 1, \dots, |V| - 1 \rbrace$. The tree edges form a DFS forest; $T_v$ is the subtree under
$v$ and $s(v) = |T_v|$ its size. In an undirected DFS every non-tree edge joins a vertex to one of its ancestors (a
*back edge*); there are no cross edges. The low-link of $v$ is the earliest vertex that $T_v$ reaches with at most one
back edge:

$$
\operatorname{low}(v) \;=\; \min\Big(\, d(v),\;\; \min_{\lbrace v,w \rbrace\ \text{back edge}} d(w),\;\; \min_{c\ \text{child of}\ v} \operatorname{low}(c) \Big)
$$

**The conditions.** For a vertex $u$ with a DFS child $c$:

$$
u \text{ is an articulation point} \iff
\begin{cases}
u \text{ is a root and has at least two children,} \\[2pt]
u \text{ is not a root and } \exists\, c :\ \operatorname{low}(c) \ge d(u),
\end{cases}
$$

$$
\lbrace u, c \rbrace \text{ is a bridge} \iff \lbrace u, c \rbrace \text{ is a tree edge and } \operatorname{low}(c) > d(u).
$$

A non-tree edge is never a bridge: it closes a cycle with tree edges. A **parallel** edge between $u$ and its child $c$
is a back edge from $c$ to $u$, so $\operatorname{low}(c) \le d(u)$ and neither copy is a bridge. That is why the code
skips only the *edge* it came by (by its id), not every edge to the parent.

**What is cut off.** If $u$ is a non-root articulation point in a component $K$, removing it leaves the pieces
$T_c$ for every child $c$ with $\operatorname{low}(c) \ge d(u)$, of $s(c)$ tables each, and one more piece with the rest:

$$
n_{\text{rest}} \;=\; |K| - 1 - \sum_{c\,:\,\operatorname{low}(c) \ge d(u)} s(c).
$$

For a root, every child's subtree is a piece. Removing a bridge $\lbrace u, c \rbrace$ leaves two sides of $s(c)$ and $|K| - s(c)$
tables. Krusgraph reports `cut_off` per table and per link: $|K| - 1 - \max(\text{piece})$ for a table and
$\min(s(c),\, |K| - s(c))$ for a link, that is how many tables lose their connection to the largest part.

**Why the conditions hold (sketch).** Take a non-root $u$ and a child $c$. Every edge that leaves $T_c$ is a back edge to
an ancestor of $c$ (no cross edges). If $\operatorname{low}(c) \ge d(u)$, no such edge reaches above $u$, so every path
from $T_c$ to the rest of $K$ passes through $u$: $u$ separates $T_c$. If instead every child has
$\operatorname{low}(c) < d(u)$, each $T_c$ has an edge to a proper ancestor of $u$ and stays connected to the rest
without $u$. A root has no ancestors, so its children's subtrees can only meet through it: it separates them exactly
when it has two or more. For a tree edge $\lbrace u, c \rbrace$, it is the only edge leaving $T_c$ exactly when no back edge from
$T_c$ reaches $u$ or above, that is $\operatorname{low}(c) > d(u)$.

**Complexity.** Every vertex is pushed and popped once and every edge is looked at twice (once from each end), so the
whole pass is

$$
O(|V| + |E|)
$$

in time and memory. The blocks come out of the same pass: tree and back edges are pushed on an edge stack, and when
$\operatorname{low}(c) \ge d(u)$ the edges down to $\lbrace u, c \rbrace$ are popped as one block.

**Facts × dimensions.** Here the direction counts. Let $\vec{G}$ have an arc $v \to w$ for every relationship from its
many side $v$ to its one side $w$, parallel arcs kept. For a fact table $f$ and a dimension $d$, let $P(f, d)$ be the
number of distinct directed paths from $f$ to $d$. On the acyclic part of what $f$ reaches it satisfies

$$
P(f, f) = 1, \qquad P(f, w) \;=\; \sum_{(v \to w) \in \vec{E}} P(f, v),
$$

evaluated in topological order (the reverse of the DFS post-order), $O(|V| + |E|)$ per fact table. A pair with
$P(f, d) \ge 2$ is flagged: a filter on $d$ can reach $f$ along two routes (a date table used twice, or a customer reached
both directly and through the order). An arc that closes a directed cycle is set aside, and the cell says
`through_cycle`: its count is then a lower bound. The path shown is a shortest one (fewest relationships, breadth-first,
ties by sorted names).

### 2. How it is written in code

All in `fabric_backend/critical.py`:

- `tarjan(nodes, links)` is the iterative DFS. An explicit stack of `(vertex, id of the edge we came by)` and a cursor
  `it[v]` into each sorted adjacency list replace recursion, so a chain of 5 000 tables runs (test
  `test_a_long_chain_needs_no_recursion`). The lines that carry the mathematics:

  ```python
  if eid == pe:                      # skip only the edge we came by, not a parallel one
      continue
  if w not in disc:                  # tree edge: discover w, d(w) = len(order)
      ...
  elif disc[w] < disc[v]:            # back edge to an ancestor: low(v) <- d(w)
      low[v] = min(low[v], disc[w])
  ...                                # after the last neighbour of v, with u its parent:
  low[u] = min(low[u], low[v])       # low(u) <- low(child)
  size[u] += size[v]                 # s(u) = 1 + sum of s(child)
  if low[v] > disc[u]:               # bridge condition
      bridges.append(pe)
  if low[v] >= disc[u]:              # u separates T_v: pop one block, record the piece (d(v), s(v))
  ```

  Because the DFS numbers $T_v$ consecutively, a piece is the slice `order[d(v) : d(v) + s(v)]`; no second search is
  needed to name its tables.
- `bearing(plan)` takes the edges from `graphs.edges` (the same sorted relationships `analyze_schema` reads), runs
  `tarjan`, and turns the slices into `bearing_tables`, `bearing_links` (each with its pieces or sides, their table
  counts and the first ten names), `blocks_with_cycles`, `self_references` and `isolated`.
- `fact_dimensions(plan, roles)` takes the fact and dimension roles of `graphs.roles` and, per fact, a breadth-first
  search for the shortest paths, an iterative DFS post-order, and the sum above over it.
- `analyze(...)` builds the `critical` block (with `summary=True` the first ten of each list); `table_impact(plan,
  table)` is what `lineage` adds for one table. `server.analyze_schema`, `server.lineage` and the stdio
  `mcp_server.analyze_schema` call them only when `critical.enabled()`.

Order is deterministic: tables sorted, adjacency lists sorted by (neighbour, edge id), results sorted by
(`-cut_off`, name).

### 3. How Krusgraph uses it, on the shop sample

With the switch on, `analyze_schema` on the shop sample (`seed.schema("shop")`: 7 tables, 6 relationships, all R1)
answers with these numbers, which `test_shop_numbers_in_the_docs` and `test_shop_low_link_trace_in_the_docs` recompute.

The DFS starts at the first table by name and visits:

| Table | $d(v)$ | $\operatorname{low}(v)$ | $s(v)$ |
| --- | --- | --- | --- |
| addresses | 0 | 0 | 7 |
| customers | 1 | 1 | 6 |
| audit_log | 2 | 2 | 1 |
| orders | 3 | 3 | 4 |
| order_items | 4 | 4 | 3 |
| products | 5 | 5 | 2 |
| categories | 6 | 6 | 1 |

The shop graph is a tree ($|E| = |V| - 1 = 6$ and connected), so there is no back edge, $\operatorname{low}(v) = d(v)$
everywhere, and all six relationships are bridges. The four bearing tables:

| Bearing table | Pieces left (tables) | `cut_off` |
| --- | --- | --- |
| orders | 3 (addresses, audit_log, customers) and 3 (categories, order_items, products) | 3 |
| customers | 4 (categories, order_items, orders, products), 1 (addresses), 1 (audit_log) | 2 |
| order_items | 4 (addresses, audit_log, customers, orders) and 2 (categories, products) | 2 |
| products | 5 and 1 (categories) | 1 |

Check one by the formula: `orders` has $d = 3$, $|K| = 7$, one child `order_items` with
$\operatorname{low} = 4 \ge 3$ and $s = 3$, so $n_{\text{rest}} = 7 - 1 - 3 = 3$: two pieces of 3, and
`cut_off` $= 6 - 3 = 3$. The bearing links begin with `order_items.order_id -> orders` and
`orders.customer_id -> customers` (3 tables cut off each), then `order_items.product_id -> products` (2).

The matrix: 3 fact tables (audit_log, order_items, orders) and 4 dimensions (addresses, categories, customers,
products) give 5 reached pairs, each by one path; `order_items` reaches `customers` by
`order_items.order_id -> orders`, `orders.customer_id -> customers`. `addresses` is reached by no fact table: it points
at `customers`, nothing points at it.

**With one more relationship.** Confirm `orders.ship_to_id -> addresses` (as in the live shop, where R5 finds it) and
the picture changes, which `test_shop_with_ship_to_closes_a_cycle_and_two_paths` checks. The DFS order stays the same,
but `orders` now has a back edge to `addresses` ($d = 0$), so
$\operatorname{low}(\text{orders}) = \operatorname{low}(\text{customers}) = 0$. The block {addresses, customers, orders} with 3 relationships is a cycle, so
`orders.customer_id -> customers` and `addresses.customer_id -> customers` stop being bearing (4 bearing links are
left), `customers` now cuts off only `audit_log`, and the matrix flags two pairs:

$$
P(\mathrm{orders}, \mathrm{customers}) = \underbrace{1}_{\text{direct}} + \underbrace{1}_{\text{via addresses}} = 2,
\qquad P(\mathrm{order\_items}, \mathrm{customers}) = P(\mathrm{orders}, \mathrm{customers}) = 2.
$$

What to do with the answer: a bearing link that rests on a weak rule (R2, R3, R4) is a good first thing to count with
`validate_plan`, because if the counts refute it, a whole piece of the schema loses its connection; a bearing table is
one to keep in a model; and a pair reached by more than one path is where a semantic model can only keep one of the
routes active (see "The counts decide which relationships are active" above). `lineage` with `table=orders` adds the
same pieces under `impact.schema_graph`, next to the Fabric items that build on the table.

On a synthetic plan of 320 tables and 482 relationships, `test_300_tables_in_bounded_time_and_deterministic` bounds
the `critical` block at 10 seconds in this sandbox and checks that two runs give the same answer; a larger schema is best read with
`detail="summary"`, which lists the first ten of each.

## Evidence state, coverage and one time budget per call (round n226, 12 November 2026)

From `docs/SCOPE-REVIEW.md` section 6, items 1 and 2. The numbers below come from the tests' counting double and the shop
rows in SQLite, and say nothing about speed.

**Evidence state** (`fabric_backend/coverage.py`). Every key and link of a plan-derived answer has one state: `counted
unique`, `counted, not unique`, `counted and holds`, `counted, holds; target key not unique`, `counted, does not hold`,
`counted in a sample, holds` (R5 over the first 200 distinct values), `declared, not counted` (K0/R0), `given, not
counted` (keys=/confirmed=), `from a pack, not counted`, `by name only` (K2–K5, R1–R4), `not counted: <reason>`, `not
checked (time)`. plan_backend and validate_plan carry them as `evidence` ({state: [ids]}, ids as review.py writes them;
plan_backend's full form also on each key and relationship); every tool that makes a plan (`coverage.PLAN_TOOLS`) carries
`coverage`, one headline and its numbers, for example on the shop sample after the check: "7 tables: 6 with a counted
key, 0 with a key by name only, 1 without a key; 6 links proposed, 6 counted, 6 hold; 1 column that looks like a
reference is unlinked." "Counted" means over the whole table in this call; a link R5 counted in a sample is said apart.

**One time budget per call** (`fabric_backend/budget.py`, `CALL_SECONDS = 45`, `KRUSGRAPH_CALL_SECONDS` overrides).
Set once per tool call in `errors.safe`; every SQL read's statement timeout is cut to what is left (at least 5 s), no read
starts after it, REST reads in `platforms/fabric.py` are cut the same way, R5 stops counting, and the check returns what
it counted, `not checked (time)` for the rest and `resume_from`. A creating call (`dry_run=false`) has no budget. A
failed counting query makes its item `not counted: <reason>`; after three failures in a row with the same error the rest
is not tried, with that reason. The workload editor's check (`workload_api.run_check`) is not under the budget: it runs
as an operation with its own progress.

**Order and scope.** `evidence.check_order`: each link right after its target's key, links touching the most linked
tables first, then the keys no link needs. On 260 keyed tables (260 links) with `max_items=200` the check now counts
100 keys and 100 links (before: 200 keys, 0 links); `resume_from=200` and `400` count the rest, every item once.
validate_plan's `tables=` scopes the check (the keys of those tables and the links with an end among them).

**Composite keys carried through** (`fabric_backend/combined_keys.py`, SCOPE-REVIEW item 3). A Power BI relationship
and a Fabric IQ relationship take one column per side. When a link of the plan needs a composite key (SAP's MANDT +
VBELN), the silver step writes one combined text column per composite key and per composite link (the parts joined by
U+001F, NULL when a part is NULL), and the semantic model and the ontology read the silver layer and relate on those
columns; their answers say so (`reads`, `combined_key_columns`). A plan with single-column links only gets no new column
and is drafted as before; a warehouse source (no silver step) and /check's project keep the source tables. On the
repository's synthetic SAP sample (not SAP data, not an SAP system): sap_sd model 0 relationships and 19 not
expressible before, 19 (10 active, 9 inactive) and 0 after; ontology 0 of 12 entity types with a key and 0 relationships
before, 10 and 19 after. sap_mm: model 0 and 8 before, 8 (7 active, 1 inactive) and 0 after; ontology 0 of 8 and 0
before, 7 and 8 after. The keys themselves are still by name or from the pack until validate_plan counts them.

## Count before claiming, and let the data propose (round F2, 15 November 2026)

`docs/SCOPE-REVIEW.md` section 6, mechanisms 4 and 5. The code is `fabric_backend/propose.py`; the scores are in
`docs/SCORES.md`. With a connection, the hosted tools' plan now runs a row profile after the name rules. Every statement
is a count; none returns a row value.

- **Keys counted in the same call.** A key by name (K2, K4, K5) or from a pack is counted (rows, NULLs, distinct) when
  the plan is made, the keys most links point at first. Its evidence state is then "counted unique" or "counted, not
  unique" in `plan_backend`'s own answer, not only after `validate_plan`. A key counted not unique stays and is listed
  (`plan.profile.not_unique`). One exception: a key by a bare name (`id`, `no`, `nr`) or a composite guess (K4, K5) with
  a NULL or with distinct values for at most 90 of 100 rows gives way when the rows offer a key in the same table
  (`No_` in a Business Central line table is the item's number, not the line's key).
- **K6, a key from the rows** where no name gives one. One aggregate statement per keyless table. A column unique and
  never NULL in two or more rows, of a type a key can have (whole number, text, uniqueidentifier), is a candidate.
  Names rank them: the first column named like an identifier, else the table's first column. A unique column that is
  neither (`rowguid`) is listed, not taken. When no single column is taken, the first two, three and four columns are
  counted together and the shortest unique combination is the key; never every column of the table (that says only
  that no row repeats) and never a combination with a column that is unique alone. A client column that leads the
  table is part of the key, and so is a company column (`CONO` in Infor M3, `DATAAREAID` in Dynamics 365 Finance and
  Operations; from general knowledge) that leads the table, is never NULL and repeats in the rows (round CK1): M3's
  `OOHEAD` is keyed by `CONO` + `ORNO` even where `ORNO` alone is unique. A company column unique alone (the company
  table itself) is the key alone, as before. R6 then links on the company column and the number on both sides, as it
  does with the client column. No name rule reads a company column: a plan without rows is unchanged. (Infor M3 and Dynamics 365 are trademarks of their owners; Krusgraph is independent.)
- **R6, a link from the rows.** For a column the names left ambiguous, an unlinked column named like a reference, a
  table's own key column that another key is named as (a subtype), a link by name whose column another key is also
  named as, and then other unlinked text columns: the values are looked up in the single-column keys of the same type
  class, one statement per column for up to eight keys. Names rank the keys the values fit (the key's own name, then a
  column that carries the table's whole name, the longer name first); between keys of one name the key with the
  fewest rows is the nearest, and that is decided over every value, never over a sample. A link is applied only with
  support from the name; whole numbers without name support are not even compared (1..n fits any dense id). What the
  rows fit without a name is in `plan.proposed` with its counts.
- **Orphans re-counted once.** When a link's values are not all in the key, one more statement counts the matches with
  both sides cast to text, then trimmed, then case folded, then without leading zeros, and the answer says for example
  "158 of 158 rows with a value match after stripping leading zeros (0 as written)". `validate_plan` adds it as
  `recount` to every relationship with orphans; the verdict stays the count as written. A link that holds only after a
  conversion is proposed, never applied: the join would need the same conversion on both sides.
- **A pack table by its key columns.** A table the SAP pack does not know by name is read as pack table P when, after
  an optional client column, its first columns are exactly P's key, it has at least two more columns the pack
  documents for P, and no other pack table with that key has as many. `plan.pack.by_signature` names each one and
  why; `signature_unresolved` names what could not be told apart (an extension table keyed like VBAK). The key is
  counted in the same call like any other. Only `plan()` uses this; `sap_model` and the pack's own tools still go by
  the table's name.

The limits: the profile stops when half of the call's time budget (45 s, `budget.py`) is used or after 60 statements per
call (`KRUSGRAPH_PROFILE_QUERIES`; `0` turns the profile off), and says what it did not reach
(`plan.profile.not_checked`). Nothing is applied from what was not counted. No time was measured: the statements are
`COUNT(DISTINCT …)` over whole tables and joins against `SELECT DISTINCT` of a key, and how long they take on a large
lakehouse is not known. The leading-zero strip is `PATINDEX` on T-SQL and `REGEXP_REPLACE` on Databricks; both statements
are parsed in the tests (sqlglot) and the T-SQL form runs on SQLite with `PATINDEX` emulated.

What the profile found that the names missed, on the corpus (`docs/SCORES.md`, synthetic rows):

| Corpus | Names missed | The profile |
| --- | --- | --- |
| AdventureWorks | the keys of 20 tables whose key is not named after the table (`BusinessEntityID` in Person, Employee, Store, Vendor); 17 links by name to the wrong table | 15 more keys right (62 of 71), 25 more links found (87 of 90), wrong links 17 to 6: `Employee.BusinessEntityID` is in Person and in BusinessEntity, and Person has fewer rows |
| SAP-shaped samples | the keys of the three Z tables | all three, the client column included |
| SAP-shaped, tables renamed | everything (0 of 12 keys) | 7 of 10 standard tables by their key columns, 11 of 12 keys, 13 of 18 links |
| Nordic-ERP-like | everything (`kus`, `oh`, `orp`, `ftgnr`) | 8 of 8 keys, 5 of 9 links; `fh.kundnr` is proposed with "158 of 158 … after stripping leading zeros" |
| Business-Central-like | 3 of 10 keys right (`No_` taken as the key of the line tables too), no link | 8 of 10 keys, 10 of 12 links |

What it gets wrong or leaves, said on the same page: two keys that are unique in the generated rows but narrower than
the declared key; an identity key of the same name in a smaller table read as a subtype
(`TransactionHistoryArchive.TransactionID`); a link with three orphan rows proposed instead of applied
(`orp.ordernr`); links whose column name says nothing (`kus.saljare`, `KUNAG`) proposed, not applied.

## Tokens per answer: the ten most used tools, before and after

Measured on 26 October 2026 with Fabric mocked and the shop rows in SQLite (`validate_plan`, `sample_rows` and
`suggest_relationships` count real rows there); bytes of the JSON answer. "Before" is the code of that morning (commit
ecaf209), "after" the compact answers of round C plus the trims of round E: `analyze_schema` without the constant
`weights` and the three per-table centrality maps (the ten most central tables keep their numbers, every role carries
its own), `plan_backend` without empty `note` fields and with `mermaid=false` on request, and `semantic_model_draft`,
`data_dictionary` and `dbt_schema` bounded at 60 000 characters with `tables` patterns for the rest.

| Tool | shop before → after | 300 tables before → after |
| --- | --- | --- |
| `list_tables` | 1 123 → 1 123 | 158 672 → 8 605 (summary) |
| `plan_backend` | 3 408 → 3 300 (2 100 with `mermaid=false`) | 443 000 → 44 585 (summary) |
| `validate_plan` | 3 344 → 3 344 | needs rows |
| `sample_rows` | 1 293 → 1 293 | needs rows |
| `analyze_schema` | 5 671 → 4 655 | 747 000 → 21 231 (summary) |
| `suggest_relationships` | 3 628 → 3 628 | 461 → 461 (no candidates without rows) |
| `join_path` | 1 348 → 1 348 | 10 832 → 10 832 |
| `semantic_model_draft` | 14 855 → 14 855 | 908 774 → 30 907 (table files left out, listed under `omitted`) |
| `data_dictionary` | 10 235 → 10 235 | 989 145 → 55 384 (cut on a line, says so) |
| `dbt_schema` | 4 290 → 4 290 | 436 916 → 56 180 (cut on a line, says so) |

`validate_plan` answers with a summary by default since round n101: the verdict line, the totals checked, passed
and failed per kind of check, and every check that failed, was not counted or holds with a warning, whole, as the full
answer has it (counts, rule, the join SQL of a pack relationship); passing checks become a count, and `left_out` says how
many there are and that `detail="full"` lists them. `detail="full"` is the earlier answer, unchanged (the golden answers
show it). Nothing is counted differently and no other query runs: the summary is written from the full answer
(`evidence.summarize`). Characters of the JSON answer, measured in `tests/test_n101_validate_summary.py`:

| Plan | `detail="full"` | summary (default) |
| --- | --- | --- |
| shop rows, local tool (6 keys, 6 relationships, 1 header amount that a join repeats) | 5 312 | 2 246 |
| shop rows, hosted tool (R5's `ship_to_id` too: 7 relationships) | 5 608 | 2 246 |
| AdventureWorks fixture, 71 tables, counts from a fixed double (1 key with duplicates, every fourth relationship with orphans, 1 empty source) | 62 235 | 8 241 |

On the shop most of the summary is the one finding that needs attention, the header amount with its explanation.

What was not changed: the `note` texts that say what a tool has and has not done live (tests pin several of them, and
they are the only place an agent sees the verification status); the GraphQL field names in `plan_backend` (they are
what `create_backend` and `describe_backend` use); the Mermaid diagram by default on small schemas (the docs promise
it; `mermaid=false` and the summary form leave it out). The shop answers are already small; the gains are on large
schemas, where a 1 MB answer is not an answer.

## SAP tables: with and without the SAP pack (rounds n20–n30; measurement corrected in n24; unit test, synthetic schema)

The SAP pack ([SAP.md](SAP.md)) on a synthetic SAP schema generated in `tests/sap_support.py` from the pack itself:
the order-to-cash, procure-to-pay, finance, pricing, business-partner and accounting-document tables with their key columns and a few
ordinary columns each, no rows, no data from any SAP system. Three ways to plan it: the name rules alone
(`plan(..., packs=False)`, Krusgraph before the pack); the name rules with every key given by the caller (`keys=`), as
someone who knows SAP keys would pass them; and the pack.

| Schema | Planned by | Keys right | Pack relationships found | Implied (shortcut) | Listed by the pack | Wrong | Wrong share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ecc, upper names, 58 tables | names | 0 of 58 | 0 of 117 | 0 | 0 | 0 | – |
| ecc, upper names, 58 tables | names+keys | 58 of 58 | 86 of 117 | 11 | 19 | 26 | 0.18 |
| ecc, upper names, 58 tables | pack (self-check) | 58 of 58 | 117 of 117 | 0 | 0 | 0 | 0.00 |
| ecc, prefix names, 58 tables | names | 0 of 58 | 0 of 117 | 0 | 0 | 0 | – |
| ecc, prefix names, 58 tables | names+keys | 58 of 58 | 86 of 117 | 11 | 19 | 26 | 0.18 |
| ecc, prefix names, 58 tables | pack (self-check) | 58 of 58 | 117 of 117 | 0 | 0 | 0 | 0.00 |
| s4hana, lower names, 52 tables | names | 0 of 52 | 0 of 103 | 0 | 0 | 0 | – |
| s4hana, lower names, 52 tables | names+keys | 52 of 52 | 64 of 103 | 6 | 10 | 14 | 0.15 |
| s4hana, lower names, 52 tables | pack (self-check) | 52 of 52 | 103 of 103 | 0 | 0 | 0 | 0.00 |

**The pack row is a self-check, not a precision figure.** The schema is generated from the pack and scored against
the pack, so it shows only that the engine applies the pack as written. Whether the pack is right about SAP is not
measured here; `validate_plan` against real rows is the only test of that, and none has been run.

**What the name rules get wrong, and what they do not.** A relationship the name rules find that the pack does not
apply is sorted into three kinds (round n24):

- *implied*: a shortcut the pack reaches through a longer path that starts with the same columns, such as
  `EKET.MANDT+EBELN` → `EKKO` where the pack has `EKET` → `EKPO` → `EKKO`. The join is right; it only skips a table.
- *listed by the pack*: partly right. The pack lists the link but does not apply it because it holds for some rows
  only (`VBPA.VBELN` → `LIKP` for the partner rows of deliveries), or the link is a shortcut whose last step is such
  a listed link (`VBAP` → `VBUK`, the status row of the same document). Never two conditional steps in a row.
- *a filtered pack join found without its filter* (round n26): `VBFA.VBELN` → `LIKP` holds for the rows whose
  `VBTYP_N` is a delivery; the name rules find the join but not the filter, so it is counted as partly right, not found.
- *wrong*: neither. In ECC 24 of the 26 are a document number read as another kind of document: `LIPS.VBELN` (a
  delivery) as an order or an invoice, `VBAP.VBELN` (an order) as a delivery, and `BSEG`/`BKPF.BELNR` (an accounting
  document) as a supplier invoice in `RBKP`/`RSEG`, or the reverse. The other 2 (`VBPA` → `VBUK`/`VBUP`) hold
  for some rows through two conditions and are counted as wrong to stay on the safe side.

The first version of this measurement (rounds n20–n23) counted every relationship outside the pack as wrong (70 in
ECC). About 25 of those were real links the pack lacked: `BUKRS` → `T001`, `LIFNR`+`BUKRS` → `LFB1`, open items →
their `BSEG` line, `KNVV` → `TVTW`/`TSPA`. They are in the pack since round n24, and the measurement sorts the rest as
above. The wrong share is wrong ÷ everything the name rules found.

Since round n25 the pack's joins on a unique column and joins valid on a date (`plan.extended`) are counted as pack relationships too; a name rule that finds a one-to-one pack join from the other end (`BUT000.PARTNER_GUID` → `CVI_CUST_LINK`) is counted as implied. The pack finds the 31 links (ECC) the name rules miss or find only without their filter, with keys given: role names such as `VBRK.KUNRG` (payer) →
`KNA1.KUNNR`, `LIPS.VGBEL`+`VGPOS` → `VBAP`, `BSEG.HKONT` → `SKB1.SAKNR`, `CVI_CUST_LINK.CUSTOMER` → `KNA1.KUNNR`, `BUT050.PARTNER1`/`PARTNER2` → `BUT000`. Without keys the name rules find nothing:
no SAP table has an `id` or `<table>_id` column. `python tests/test_sap_inference.py` prints the table; the numbers are
asserted in that test. Schemas without SAP tables plan exactly as before (the golden tests are unchanged).

## More than two tables: the join tree (round GRAPH2a, 24 December 2026)

`join_path` answers for two tables: the shortest and the safest chain of relationships between them. A report rarely
asks about two: "quantity by customer and product category" touches `customers`, `products` and `categories`, and
none of them is linked to another directly. With the operator switch `KRUSGRAPH_JOIN_TREE=1` (off by default), `join_path`
takes `tables=[...]`; the tables to connect are `start`, `end` and `tables` together, and with three or more the
answer is the cheapest **join tree** over the plan, the SQL that joins along it, its **grain**, and where it would
repeat rows. With two tables, or with the switch off, the answer is byte for byte the one above (with the switch off
the tool's parameters are as before, and a `tables` argument is ignored like any argument the tool does not have).

This section has three parts: the mathematics, how it is written in the code, and how Krusgraph uses it, with a worked
example on the synthetic shop whose numbers a test recomputes (`tests/test_graph2a_join_tree.py`).

### 1. The mathematics

**The graph.** The plan is a graph $G = (V, E)$: the tables are the nodes $V$, $n = |V|$, and each relationship is an
edge $e = \lbrace u, v \rbrace \in E$, $m = |E|$, with its many side and its one side. Each edge carries the certainty $w(e) \in (0, 1]$
of the rule that found it (declared or confirmed $1.0$, checked against the rows $0.9$, R1 $0.8$, R2 $0.6$, R3 and R4
$0.5$) and the cost

$$c(e) = \frac{1}{w(e)}, \qquad c(H) = \sum_{e \in E(H)} c(e) \quad \text{for a subgraph } H .$$

This is the same cost as the safest path of `join_path`: a declared link costs $1$, an R1 link $1.25$, an R4 link
$2$. The distance $\delta(u, v)$ is the cost of the cheapest path from $u$ to $v$ (Dijkstra), $\delta(u, v) = \infty$
when none exists.

**The Steiner tree problem.** Given the tables asked, the *terminals* $K \subseteq V$ with $k = |K|$, find

$$T^{*} = \operatorname*{arg\,min} \Big\lbrace\, c(T) \;:\; T \subseteq G \text{ is a tree},\ K \subseteq V(T) \,\Big\rbrace.$$

The tree may pass through tables nobody asked for, the *Steiner nodes* $V(T) \setminus K$. Two special cases are
familiar: $k = 2$ is the shortest path, and $K = V$ is the minimum spanning tree. In general the problem is NP-hard
(it is one of Karp's 21 NP-complete problems, 1972), but only in $k$: for a fixed number of terminals it is solved
exactly in time polynomial in $n$.

**Dreyfus–Wagner (1971).** For $X \subseteq K$ and a node $v$, let $S(X, v)$ be the cost of the cheapest tree that
connects $X \cup \lbrace v \rbrace$. Then

$$S(\lbrace t \rbrace, v) = \delta(t, v),$$

$$S(X, v) = \min_{u \in V} \Big[\, \delta(v, u) + \min_{\emptyset \neq X' \subsetneq X} \big( S(X', u) + S(X \setminus X', u) \big) \Big] \qquad (|X| \ge 2),$$

and for any $q \in K$ the answer is $c(T^{*}) = S(K \setminus \lbrace q \rbrace,\ q)$.

*Why it holds.* Take a cheapest tree for $X \cup \lbrace v \rbrace$ and walk from $v$ along the tree until the first node $u$ that
is a terminal or has degree at least three (if $v$ itself has degree two or more, $u = v$). The walk is a path, so it
costs at least $\delta(v, u)$. At $u$ the rest of the tree falls into at least two subtrees, which split $X$ into a
nonempty $X'$ and the nonempty rest (when $u \in X$, $X' = \lbrace u \rbrace$ and $S(\lbrace u \rbrace, u) = 0$). Each subtree connects its
part of $X$ with $u$, so it costs at least $S(X', u)$ or $S(X \setminus X', u)$. The right-hand side is therefore at
most the cheapest tree; it is also at least it, because every term is the cost of a connected subgraph containing
$X \cup \lbrace v \rbrace$, and a connected subgraph contains a spanning tree that costs no more.

*Cost.* There are $2^{k-1}$ subsets of $K \setminus \lbrace q \rbrace$; over all of them, the pairs $(X, X')$ with
$X' \subsetneq X$ number at most $3^{k-1}$ (each terminal is in $X'$, in $X \setminus X'$ or outside $X$). With all
distances computed first (Dijkstra from every node, $O(n m + n^2 \log n)$), the inner minimum costs $O(3^k n)$ in all
and the outer minimum $O(2^k n^2)$:

$$O\big(3^{k} n + 2^{k} n^{2} + n m + n^{2} \log n\big).$$

Krusgraph computes the outer minimum as a Dijkstra run per subset instead of a minimum over all $u$ (the variant of
Erickson, Monma and Veinott, 1987): the inner minimum at each $u$ is the starting distance of $u$, and the Dijkstra adds
the cheapest $\delta(v, u)$. That gives the same values in

$$O\big(3^{k} n + 2^{k} (m + n \log n)\big),$$

without the table of all distances. For $k = 8$ tables over $n = 300$ that is $3^7 \cdot 300 = 656\,100$ split
evaluations and $2^7 = 128$ Dijkstra runs.

**Fewer tables before the exact search.** Every node $v$ of a cheapest tree is joined to each terminal $t$ by a path in
that tree, so $\delta(t, v) \le c(T^{*})$. With any tree $T$ already found,

$$v \in V(T^{*}) \;\Longrightarrow\; \max_{t \in K} \delta(t, v) \;\le\; c(T^{*}) \;\le\; c(T),$$

so the exact search runs only over the nodes within $c(T)$ of every terminal, where $T$ is the approximate tree below.

**The 2-approximation (Kou, Markowsky and Berman, 1981).** (1) Build the complete graph on $K$ with edge weights
$\delta(s, t)$, the *metric closure*. (2) Take its minimum spanning tree $M$. (3) Replace each edge of $M$ by a cheapest
path in $G$. (4) Take a minimum spanning tree of the union and (5) remove, again and again, any leaf that is not a
terminal. With $\ell$ the number of leaves of $T^{*}$,

$$c(T_{\mathrm{KMB}}) \;\le\; 2\Big(1 - \frac{1}{\ell}\Big)\, c(T^{*}) \;\le\; 2\Big(1 - \frac{1}{k}\Big)\, c(T^{*}).$$

*Why it holds.* Double every edge of $T^{*}$: the result has an Euler tour of cost $2\,c(T^{*})$ that passes every
node of $T^{*}$, every terminal included. Its $\ell$ leaves cut the tour into $\ell$ stretches from leaf to leaf;
leaving out the dearest stretch (its nodes are visited elsewhere on the tour) leaves a walk of cost at most $(1 - 1/\ell) \cdot 2\,c(T^{*})$ that still visits every
terminal. Visiting the terminals in the order of that walk is a path in the metric closure, and by the triangle
inequality for $\delta$ it costs no more than the walk. A path through all terminals is a spanning tree of the closure,
so $c(M)$ is at most that. Steps (3) to (5) never add cost: the paths may share edges (counted once), and a spanning
tree and the removal of leaves only drop edges. Every leaf of $T^{*}$ is a terminal (a Steiner leaf could be cut off
for less), so $\ell \le k$.

**Ties.** Let $T$ be the exact tree. If another tree $T' \neq T$ has the same cost, then $T'$ is not a proper subtree of
$T$ (costs are positive), so some edge $e$ of $T$ is not in $T'$, and the cheapest tree of $G - e$ costs $c(T)$ again.
So searching once more with each edge of $T$ left out finds whether $T$ is the only cheapest tree, and at least one
other when it is not.

**The grain and doubled rows.** Orient each edge from its many side to its one side. Joining along an edge in that
direction matches a row with at most one row on the other side (the one side's key is unique); joining against it
matches a row with every row that refers to it. For a node $r$ of the tree:

$$r \text{ is the grain of } T \iff \text{every edge of } T, \text{ walked away from } r, \text{ goes many} \to \text{one}.$$

Then every row of the join is one row of $r$ with at most one row of each other table, so the join has at most $|r|$
rows and repeats none of them (an inner join drops the rows whose reference finds nothing). The grain is unique: on the
path from $r$ to another node $r'$ the edges point away from $r$, so walked from $r'$ the first one goes one $\to$ many.
Count, for each node, the edges whose one side it is: a tree with $N$ nodes has $N - 1$ edges, so if no node is the
one side of two edges, exactly one node is the one side of none, every edge points away from it, and it is the grain.
So a tree without a grain has a node $p$ that is the one side of two edges, from tables $A$ and $B$. A row $x$ of $p$ is then
joined with all $|A_x|$ rows of $A$ and all $|B_x|$ rows of $B$ that refer to it,

$$|A_x| \cdot |B_x| \ \text{rows for } x, \qquad \text{so} \qquad \sum_{\text{join}} a = \sum_{y \in A} a(y)\, |B_{p(y)}|$$

for an amount $a$ of $A$ in the join of $A$, $p$ and $B$: each row of $A$ counts once per row of $B$ that shares its
$p$ row. A table's rows can repeat in the join exactly when it is not the grain, and the answer says so for each table
with amount columns.

### 2. How it is written in the code

All of it is in `fabric_backend/join_tree.py`, plain Python, no data read, deterministic.

| Step | Function | What it does |
| --- | --- | --- |
| Graph and costs | `Graph.__init__` | Nodes are the tables in name order. Each relationship costs `round(1 / graphs.certainty(r), 4)`, kept as an integer of 1/10 000 (`UNIT`), so equal trees compare equal exactly. Between two tables only the cheapest link is kept; equally cheap ones (sold-to and payer) are ordered by the words of `role`, then by name, and listed under `also`. |
| Distances | `Graph.dijkstra` | Multi-source Dijkstra with a heap ordered by (distance, node index) and strict improvement only, so the same plan gives the same tree. |
| Exact | `dreyfus_wagner` | `S[X]` for the subsets of all terminals but the last; each unordered split once (the part with the lowest terminal); `split[X][v]` is the inner minimum; the Dijkstra from those values is the outer minimum; `rebuild` walks the back pointers; an `assert` checks that the rebuilt tree costs exactly `S[full][q]`. |
| Approximate | `kmb`, `_spanning`, `_prune` | Metric closure from the terminals' Dijkstra runs, Kruskal on it in (distance, names) order, each edge expanded to its shortest path, Kruskal on the union, non-terminal leaves cut. |
| Choice | `tree` | Terminals not connected over the key joins are tried again with the plan's conditional links (cost plus `CONDITIONAL_EXTRA` = 2); still not connected is an error that names the groups. Exact when `k <= EXACT_TERMINALS` (8) and at most `EXACT_TABLES` (300) tables are within the approximate tree's cost of every terminal; otherwise approximate. More than `MAX_TERMINALS` (30) is an error. |
| Ties | `tree`, `_rank` | One more exact search per tree edge with that edge left out (`banned=`); the trees found are ordered by: a grain exists, the words of `role`, fewer conditional links, the sorted list of their links. |
| Grain, doubled rows | `grain`, `_first_down`, `_answer` | Breadth first from a table: the first one-to-many step names where its rows repeat. The fan-out check per pair of tables asked reuses `paths.fan_out` on the tree path between them. |
| SQL | `_sql` | `FROM` the grain (or the first table asked), then `JOIN` in breadth-first order, so every `ON` refers to a table joined before it; a conditional link's condition is in its `ON` (`paths._extra_on`). |
| The tool | `answer` | With the switch off or two tables: `paths.join_path`, unchanged. `server.join_path` and `mcp_server.join_path` register the variant with `tables` only when `join_tree.on()` at start. |

The heart of the exact search, the recurrence as code:

```python
for X in range(1, full + 1):                      # subsets of the terminals but the last, smaller ones first
    ...
    for v in nodes:                               # the inner minimum: split X at v
        best[v] = min(S[s1][v] + S[X ^ s1][v] for s1 in subs)
    S[X], back[X] = g.dijkstra({v: best[v] for v in nodes if best[v] < INF}, allowed, banned)   # + delta(v, u)
cost = S[full][q]
```

### 3. How Krusgraph uses it

With `KRUSGRAPH_JOIN_TREE=1` on the server (hosted or local), an agent or a person asks `join_path` with
`start="customers"`, `end="products"` and `tables=["categories"]` (and, on the hosted server, the workspace and the
source as for any plan).

**Worked example (the synthetic shop, without rows read).** The shop's six relationships are all R1, certainty $0.8$,
cost $1.25$. The terminals are $K = \lbrace \texttt{categories}, \texttt{customers}, \texttt{products} \rbrace$, $k = 3$. Distances
from two of them:

| $v$ | `categories` | `products` | `order_items` | `orders` | `customers` | `addresses` | `audit_log` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| $\delta(\texttt{categories}, v)$ | 0 | 1.25 | 2.5 | 3.75 | 5 | 6.25 | 6.25 |
| $\delta(\texttt{customers}, v)$ | 5 | 3.75 | 2.5 | 1.25 | 0 | 1.25 | 1.25 |

With $q = \texttt{products}$ and $X = \lbrace \texttt{categories}, \texttt{customers} \rbrace$, the split at each $u$ is
$S(\lbrace \texttt{categories} \rbrace, u) + S(\lbrace \texttt{customers} \rbrace, u)$, which is $5$ for every table on the chain from
`categories` to `customers` and $7.5$ for `addresses` and `audit_log`. The answer is

$$S(X, \texttt{products}) = \min_u \big[\, 5 + \delta(u, \texttt{products}) \big] = 5 + 0 = 5 = 4 \times 1.25 ,$$

the tree `customers ← orders ← order_items → products → categories` with two Steiner tables, `orders` and
`order_items`. The approximate tree costs 5 as well, and 5 of the 7 tables are within 5 of all three terminals, so the
exact search runs over those 5. Leaving out each of the 4 links in turn gives no other tree of cost 5. Every link,
walked away from `order_items`, goes many → one, so the grain is `order_items`: one row per order line, and its
`quantity` is not repeated. The answer (cut):

```json
{"tree": {"algorithm": "exact (Dreyfus-Wagner)", "cost": 5.0, "links": 4, "through": ["order_items", "orders"],
          "ties": "none: no other tree of the same cost"},
 "grain": {"table": "order_items"},
 "amounts": [{"table": "order_items", "columns": ["quantity"], "repeated": false}]}
```

```sql
SELECT TOP (100) t3.[customer_id] AS [customers_customer_id], t2.[product_id] AS [products_product_id], t4.[id] AS [categories_id]
FROM [shop].[order_items] AS t0
JOIN [shop].[orders] AS t1 ON t0.[order_id] = t1.[order_id]
JOIN [shop].[products] AS t2 ON t0.[product_id] = t2.[product_id]
JOIN [shop].[customers] AS t3 ON t1.[customer_id] = t3.[customer_id]
JOIN [shop].[categories] AS t4 ON t2.[category_id] = t4.[id]
```

**Where totals would repeat.** `tables = {audit_log, orders, customers}` gives the tree
`audit_log → customers ← orders`, cost $2 \times 1.25 = 2.5$, with no grain: `customers` is the one side of both links,
so each order is joined to every audit event of its customer. The answer gives the SQL, and `fan_out` names
`customers`, the two branches, and what to do instead: sum each side to the key of `customers` first and join the sums.

**Measured against an answer key.** `examples/graph_map_measure/trees.py` asks the hosted tool offline (the rows in
SQLite, no Fabric) 16 questions of three or four tables on the shop, the mill and the SAP sample, whose trees, grains
and fan-out tables were written by hand in `questions_trees.json` before the script ran. The tree, the grain and the
fan-out are those of the key in 15 of 16. The one that differs, `shop-t03`, asks for the cities of the *customer's*
addresses; with the rows read, the plan also has `orders.ship_to_id → addresses` (R5), and the tree over it costs 4.5
against 5 through `customers`, so the answer is the ship-to address. The cheapest tree is cheapest by certainty, not by
meaning. Over `synth(300)` (300 tables, 806 relationships), 18 random sets of 3 to 8 tables (seed 7): the
approximate tree cost more than the exact one in 10, at most $1.2308$ times as much (20 against 16.25 for 7 tables),
inside the bound $2(1 - 1/7) \approx 1.71$. `results_trees.json` has every number.

**What the tree cannot know.** Which of two equally cheap trees or links your question means (the answer says
`ties` or `choose`; `role=` picks), whether a cheaper tree means what you mean (shop-t03 above), and how many rows the
join returns: no row is read for the tree. A grain says rows do not repeat; it does not say that every reference finds
its row (`validate_plan` counts that).

## Rerunning

```
python -m pytest -q tests/test_inference_quality.py tests/test_infer_rules.py tests/test_compact_outputs.py
PYTHONPATH=. python tests/test_inference_quality.py       # the table above, plus the missed and wrong items per schema
```

These numbers are for the repository and this page only; the website does not quote them.

## How the tools describe themselves (round n18, 28 October 2026)

Every parameter of the hosted tools (36 then) has a description in tools/list (`inputSchema.properties.*.description`),
defined once per shared parameter in `fabric_backend/tool_params.py`; `tests/test_tool_descriptions.py` fails on a
parameter without one and on an instructing phrase in a description. Size of the hosted tools/list: the tools array of
`server.mcp.list_tools()` as compact JSON (`separators=(",", ":")`, `ensure_ascii=False`), in characters; "tool
descriptions" is the sum of the `description` strings, "parameter schemas" the sum of each `inputSchema` as compact
JSON (with the parameter descriptions in it); the rest is names, titles, annotations and outputSchema. "Read-only" is
the 28 tools with `readOnlyHint: true`. Tokens are estimated as characters / 4, not counted by a tokenizer.

| | all 36: characters | ≈ tokens | tool descriptions | parameter schemas | read-only 28: characters |
| --- | ---: | ---: | ---: | ---: | ---: |
| before n18 (8a87132) | 59 384 | ≈ 14 800 | 19 739 | 24 499 | 43 946 |
| after n18 (cd4f7d9) | 93 278 | ≈ 23 300 | 15 197 | 63 048 | 67 165 |
| after n26 | 80 672 | ≈ 20 200 | 14 768 | 50 875 | 57 974 |

n18 made the tool descriptions shorter (−23 %), but the parameter descriptions (meaning, format, default and an
example) added more than that saved, so the whole listing grew by 57 %. Most of the growth was the shared parameters
repeated in each tool: `confirmed` and `keys` (18 read-only tools each) with their examples. Round n26 shortened those
shared descriptions and moved what holds for every tool (where a workspace, source or API name comes from, that
`confirmed` is not an approval flag and its optional fields, that `tables` never narrows the plan itself) to the
server's instructions, which are sent once. The read-only listing is 14 % smaller than after n18; the goal of 30 % was
not reached, because about half of what remains is schema structure (types, titles, `anyOf`, defaults, annotations,
outputSchema) that may not change, and cutting the rest further would remove meaning or the examples for `confirmed` and
`keys`. `tests/test_tool_descriptions.py` caps the read-only listing at 60 000 characters.

### Structured output, a possible change after the listing

Each tool's outputSchema is `{result: string}` with JSON text inside; the descriptions name the fields of that JSON
and the error shape `{error, kind, hint}`. Once the connector is listed, the tools could return structured content
with a real outputSchema per tool (and the error as its own shape), so a client can read fields without parsing text.
Not now: the catalog reviews the current format.
