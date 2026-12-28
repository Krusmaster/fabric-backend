# A second company through the same path: where the rules hold and where they do not

The [first example](EXAMPLE-ONE-COMPANY.md) follows Alpha AB. This page does the same with a company built to be
different, Zulu Pumpen GmbH, to see whether the rules hold or only fitted the first example. Ten errors are hidden in
its data. All ten are found; three of them only since round GOLDSUM1. The page also lists what Krusgraph got wrong, and
what it still gets wrong.

**Synthetic.** Zulu Pumpen, its customers, suppliers, numbers and amounts are made up. No number was looked up in a
register.

**Not run in Fabric.** The rows are in SQLite on a developer's machine, and the drafted SQL ran there. No lakehouse,
notebook, semantic model or report was created. The known answer was written down and committed before any tool read the
data, and `tests/test_e2e2_second_company.py` and `tests/test_goldsum1_gold_totals.py` check this page's numbers on every
change.

**Behind switches.** An operator turns the checks on; the list is [at the end](#the-switches-used).

## The company

Zulu Pumpen makes pumps. A German and a Swedish unit share one SAP system and invoice in EUR, SEK and USD.

| Where | What is there |
| --- | --- |
| SAP (`sap`) | 28 tables: sales, deliveries, billing, purchasing, stock and finance, in two company codes |
| Dynamics 365 Sales (`crm`) | 8 tables landed from Dataverse: accounts, contacts, opportunities and their lines |
| The order portal (`portal`) | 11 tables in Zulu's own SQL Server database, first read from an export file, then landed |

What makes it harder than Alpha AB:

- Every SAP key begins with the client. A few rows of a test client are in the extract.
- Customer 1 is `0000010001` in SAP, `10001` in Dynamics 365 and a whole number in the portal.
- The portal mixes German and English names, and its landed tables declare no keys.
- Rows are deleted by a mark (`IsDelete`, `IstGeloescht`) and stay in the lake.
- A customer history has several rows per customer.
- `Employees.CategoryId` is a pay category. Its name says it is a product category.

## The ten hidden errors, and what finds them

| What was hidden | Found by | What Krusgraph says |
| --- | --- | --- |
| Rows of the test client 200 | The check of the links | "1 of 15 rows (6.7%) point at nothing", from the order to its sales organisation |
| One customer has two records in SAP | The customer match | "1 crm.account row shares an identifier with more than one sap.KNA1 row: never joined" |
| An order line without its order | The check of the links | "1 of 16 rows (6.2%) point at nothing" |
| A bill whose accounting document is missing | The check of the links | "1 of 13 rows (7.7%) point at nothing", from the bill to the ledger |
| A portal article names an SAP material that does not exist | The product match | "6 of 7 portal products found in SAP (86 %), by a stored product number. A finding, not a link." |
| A won opportunity is deleted in Dynamics 365 | The row checks, RC1 | "1 of 11 rows in crm.opportunity is marked deleted in the source (IsDelete)" |
| A customer has two current rows in the history | The row checks, RC2 | "1 of 10 records in portal.CustomerHistory has more than one current row" |
| A bill in USD is posted in EUR | The row checks, RC3 | "1 of 12 billing documents in sap.VBRK has an accounting document in another currency" |
| A supplier invoice is posted twice | The row checks, RC4 | "This may be an invoice posted twice, or a supplier that used the reference again: a candidate to look at, not a finding" |
| An accounting document does not balance | The row checks, RC5 | "1 of 18 documents in sap.BSEG does not add up to zero in company code currency" |

The row checks also name two rows that were not planted as errors: a customer and an order that the portal itself
deleted. Both marks are true.

## How the answers score against the known answer

"Before" is Krusgraph as it was when the known answer was committed. "After" is with the fixes made since and the switches
[at the end](#the-switches-used) on.

| Step | Counted | Before | After |
| --- | --- | --- | --- |
| Links in SAP | 61 | 58 right, 0 wrong, 3 missed | 61 right, 0 wrong, 0 missed, with `KRUSGRAPH_SAP_LINKS` on |
| Links in Dynamics 365 | 7, and 8 that depend on a type column | all right | the same |
| Links in the portal | 13 | 9 right, 2 wrong, 4 missed | 13 right, 0 wrong, 0 missed |
| Customers joined across systems | 28 pairs | 9 right, 0 wrong, 19 missed | 21 right, 0 wrong, 7 missed |
| Products joined across systems | 16 pairs | 5 right, 0 wrong, 11 missed | 14 right, 0 wrong, 2 missed |
| Hidden errors | 10 | 4 found | 10 found |
| Totals from the drafted gold SQL | 5 | 2 right as they come | 5 right as they come, with `KRUSGRAPH_TRUE_TOTALS` on |
| Sums drawn on the report draft | 5 | 0 | 5, with `KRUSGRAPH_REPORT_AMOUNTS` on |

The customer pairs still missed belong to rows that Krusgraph leaves apart on purpose, such as the customer with two SAP
records, or that share no number.

## Step by step

### 1. Read the portal from its export

`plan_migration` reads the file the portal's administrator would send. The file declares some keys and links and holds no
rows. The plan finds 12 of the 13 links. Two more are wrong, and the rows will show it: the pay category, and the
history's own row number.

**Next:** land the tables.

### 2. Read the three systems together

`plan_backend` reads 47 tables as one plan. Every table has a key. One key is short: SAP's stock table `MARD` is given
client, material and plant, which is unique in these rows, but the storage location belongs to it. With
`KRUSGRAPH_SAP_LINKS` on, the storage location is in the key, and three more links are read: the supplier's reconciliation
account, and the plant of an order item and of a delivery item.

With `KRUSGRAPH_LINK_CHECK` on, a link read from a name is counted before it is used:

```text
none of the 3 value(s) of Employees.CategoryId looked up is in Categories.CategoryId
```

It is listed as a proposal instead. If it is right after all, you confirm it.

**Next:** count the rest.

### 3. Count against the rows

`validate_plan` finds seven links with rows that point at nothing. Five come from the test client's order, one from the
missing accounting document and one from the order line.

**Next:** load only the client you use, and ask about the bill and the order line.

### 4. Find the same customer and product

SAP and Dynamics 365 are systems Krusgraph has a list for. The portal is not, so before this round it took no part. With
`KRUSGRAPH_OWN_MASTERS` on, its customer and product tables are found by their names, their keys and the orders that
refer to them:

```text
8 of 8 portal customers found in SAP (100 %), by a stored customer number. Accept is offered.
7 of 7 Dynamics 365 customers found in SAP (100 %), by customer number. Accept is offered.
5 of 5 SAP products found in portal (100 %), by GTIN. Accept is offered.
```

**Next:** go through the findings, then accept.

### 5. Build the gold views, and check the totals

| Total | Known answer | By default | With `KRUSGRAPH_TRUE_TOTALS` on |
| --- | --- | --- | --- |
| Ordered in SAP | EUR 19,113; USD 7,590; SEK 74,140 | The same | The same |
| Purchased | EUR 23,000; USD 4,500; SEK 22,000 | The same | The same |
| Invoiced | EUR 16,038; USD 7,590; SEK 74,140 | EUR 15,238: a bill of 1,800 is left out and a credit memo of 500 is added instead of taken away | The same |
| Ordered in the portal | EUR 13,838; SEK 54,340 | Too high until you leave the deleted order out | The same |
| Won in Dynamics 365 | EUR 10,670; USD 7,590; SEK 14,080 | EUR 20,669 until you leave the deleted opportunity out | The same |

What the switch does:

- **A row whose link finds nothing is kept.** A new column, `missing_links`, names the link. The silver notebook keeps the
  row too, and still reports it.
- **Three kinds of rows are left out:** a line whose own document is missing, a row the source marks as deleted, and rows of
  an SAP client with no company code. The answer has the SQL that counts them and their amounts.
- **An SAP billing amount gets a second column,** `NETWR_signed`: credit memos and cancellations are minus, pro forma bills
  and invoice lists are 0. Sum that one. The stored amount stays beside it. The bill's category (`VBTYP`) decides, as SAP
  describes it in [Sales Overview](https://help.sap.com/doc/saphelp_nw74/7.4.16/en-US/92/f31051b51bfc50e10000000a441470/content.htm).

By default a gold view keeps only rows whose links are found. With the wrong link on the pay category, the views over the employees and
over the portal's orders and order lines were **empty**. That is why the links are now counted first.

**The other drafts.** Since round DRAFTSUM1 the same switch gives the same rules outside Fabric's gold views. The tests run each
draft's SQL in SQLite:

| Draft | By default | With `KRUSGRAPH_TRUE_TOTALS` on |
| --- | --- | --- |
| Databricks pipeline, invoiced in EUR | 15,238 | 16,038 |
| Databricks metric view, Snowflake semantic view and dbt, invoiced in EUR | 17,038: the credit memo is added | 16,038 |
| Databricks metric view, dbt and T-SQL views, won in EUR | 20,669 | 10,670 |
| Snowflake semantic view and shared customer, ordered in SAP | 77,777 too much: an order in a test client | The known answer |
| Shared customer, ordered in the portal | 3,600 too much: a deleted order | The known answer |
| Customer 360, invoiced | 1,000 too much | The known answer |
| Drafted query (`answer_query_draft`), invoiced in EUR | 17,038: the credit memo is added | 16,038 |

A shared customer that is marked deleted is left out, and its orders are kept without a `customer_key`. An SAP order that is a
credit memo request (`VBTYP` K) or a return (H) gets a minus in `NETWR_signed`, from the same SAP page.

**Next:** the dry run for the semantic model, the report and the ontology.

### 6. The semantic model, the report, the ontology and the data dictionary

These were drafted and read, not opened in Fabric or Power BI.

- The model no longer sums a deletion mark, a version number, a status code or a price per unit. It still offers a sum of
  the portal's SAP order number. Leave that out.
- By default the report draft shows row counts and units. With `KRUSGRAPH_REPORT_AMOUNTS` on, a second page draws the five
  sums of step 5, and its tables split them by currency where the table or its header has one, and by the deletion mark. In
  Dynamics 365 the currency is in a table of its own: by default the page says that it found none, and with
  `KRUSGRAPH_TRUE_TOTALS` on it splits by that table's code. It draws no month chart,
  because no model here has a date table.
- With `KRUSGRAPH_TRUE_TOTALS` on, the model's own sums leave deleted rows out and take credit memos away. Worked out on
  the rows, they give the known answers for invoiced, won and the portal's orders.
- In the ontology every SAP and Dynamics 365 type has a key. Three portal types have a key of two or more columns and
  need the combined key that the silver notebook adds.
- The data dictionary marks 15 of the 20 columns with personal data and no other column. It misses SAP's user names
  (`ERNAM`, `USNAM`) and `Ansprechpartner` (contact person).

### 7. Ask a question

"Total actual value per account" now sums the actual value; before, it summed the estimated value. With
`KRUSGRAPH_ROW_CHECKS` on, a sum over several currencies says so when the currency is a column of the table or its header.
"Per currency" and "per month" get no SQL here: no table has that name, and the answer says so.

## What the example does not show

- It is small, and made by the same people who make the rules. Your own data is the better test.
- It has not been run in Fabric or on the SQL analytics endpoint. With `KRUSGRAPH_TRUE_TOTALS` on, the silver notebook, the
  gold SQL and the check for SAP and Dynamics 365 are run on a local Spark by the tests.
- The links between the portal's orders and SAP's orders are not found. `Bestellungen.SapAuftrag` holds the number, but
  the rows are too few and the portal has no document table that Krusgraph knows.
- Some totals are still not adjusted: a bill between two company codes counts as a sale, and without
  `KRUSGRAPH_TRUE_TOTALS` the drafted query adds deleted rows and credit memos.
- Nothing is corrected in the source. Every finding is for a person.

## Run it yourself

```bash
python -m pytest -q tests/test_e2e2_second_company.py tests/test_goldsum1_gold_totals.py tests/test_draftsum1_totals.py
```

The company is in `tests/fixtures/second_company.py`: `data()` gives the tables, `export()` the portal's file, `ERRORS`
the hidden errors, and `truth()` the right numbers.

## The switches used

New with this example: `KRUSGRAPH_LINK_CHECK`, `KRUSGRAPH_OWN_MASTERS`, `KRUSGRAPH_ROW_CHECKS`, and since round GOLDSUM1
`KRUSGRAPH_TRUE_TOTALS` and `KRUSGRAPH_SAP_LINKS`. From before:
`KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_CARD_MASTERS`, `KRUSGRAPH_CONCEPT_MASTERS`, `KRUSGRAPH_ID_CHECKS`,
`KRUSGRAPH_PLAN_MATCHES`, `KRUSGRAPH_DB_EXPORT` and `KRUSGRAPH_REPORT_AMOUNTS`. Each is described in [OPERATIONS.md](OPERATIONS.md).

SAP is a trademark of SAP SE; Dynamics 365, SQL Server, Microsoft Fabric and Power BI are trademarks of Microsoft.
Krusgraph is independent of them.
