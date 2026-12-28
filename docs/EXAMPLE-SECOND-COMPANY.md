# A second company through the same path: where the rules hold and where they do not

The [first example](EXAMPLE-ONE-COMPANY.md) follows Alpha AB. This page does the same with a company built to be
different, Zulu Pumpen GmbH, to see whether the rules hold or only fitted the first example. Ten errors are hidden in
its data. Seven are found. The page also lists what Krusgraph got wrong, and what it still gets wrong.

**Synthetic.** Zulu Pumpen, its customers, suppliers, numbers and amounts are made up. No number was looked up in a
register.

**Not run in Fabric.** The rows are in SQLite on a developer's machine, and the drafted SQL ran there. No lakehouse,
notebook, semantic model or report was created. The known answer was written down and committed before any tool read the
data, and `tests/test_e2e2_second_company.py` checks this page's numbers on every change.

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
| A bill in USD is posted in EUR | **Not found** | No rule compares a bill's currency with its accounting document |
| A supplier invoice is posted twice | **Not found** | No rule looks for the same supplier, reference and amount |
| An accounting document does not balance | **Not found** | The balance is checked in a SIE file, not in SAP's ledger tables |

The row checks also name two rows that were not planted as errors: a customer and an order that the portal itself
deleted. Both marks are true.

## How the answers score against the known answer

"Before" is Krusgraph as it was when the known answer was committed. "After" is with the fixes made since and the switches
[at the end](#the-switches-used) on.

| Step | Counted | Before | After |
| --- | --- | --- | --- |
| Links in SAP | 61 | 58 right, 0 wrong, 3 missed | the same |
| Links in Dynamics 365 | 7, and 8 that depend on a type column | all right | the same |
| Links in the portal | 13 | 9 right, 2 wrong, 4 missed | 13 right, 0 wrong, 0 missed |
| Customers joined across systems | 28 pairs | 9 right, 0 wrong, 19 missed | 21 right, 0 wrong, 7 missed |
| Products joined across systems | 16 pairs | 5 right, 0 wrong, 11 missed | 14 right, 0 wrong, 2 missed |
| Hidden errors | 10 | 4 found | 7 found |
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
client, material and plant, which is unique in these rows, but the storage location belongs to it.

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

| Total | Known answer | From the drafted SQL |
| --- | --- | --- |
| Ordered in SAP | EUR 19,113; USD 7,590; SEK 74,140 | The same |
| Purchased | EUR 23,000; USD 4,500; SEK 22,000 | The same |
| Invoiced | EUR 16,038; USD 7,590; SEK 74,140 | USD and SEK the same. EUR is 1,800 short: the bill without an accounting document is left out |
| Ordered in the portal | EUR 13,838; SEK 54,340 | The same, once the deleted order is left out |
| Won in Dynamics 365 | EUR 10,670; USD 7,590; SEK 14,080 | The same, once the deleted opportunity is left out |

Two things to know. A view does not leave deleted rows out for you: with them, "won" is 9,999 too high. And SAP
stores a credit memo's amount without a minus sign, so take it away yourself.

A gold view keeps only rows whose links are found. With the wrong link on the pay category, the views over the employees and
over the portal's orders and order lines were **empty**. That is why the links are now counted first.

**Next:** the dry run for the semantic model, the report and the ontology.

### 6. The semantic model, the report, the ontology and the data dictionary

These were drafted and read, not opened in Fabric or Power BI.

- The model no longer sums a deletion mark, a version number, a status code or a price per unit. It still offers a sum of
  the portal's SAP order number. Leave that out.
- By default the report draft shows row counts and units. With `KRUSGRAPH_REPORT_AMOUNTS` on, a second page draws the five
  sums of step 5, and its tables split them by currency where the table or its header has one, and by the deletion mark. In
  Dynamics 365 the currency is in a table of its own, and the page says that it found none. It draws no month chart,
  because no model here has a date table.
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
- It has not been run in Fabric, on Spark or on the SQL analytics endpoint.
- The links between the portal's orders and SAP's orders are not found. `Bestellungen.SapAuftrag` holds the number, but
  the rows are too few and the portal has no document table that Krusgraph knows.
- Nothing is corrected in the source. Every finding is for a person.

## Run it yourself

```bash
python -m pytest -q tests/test_e2e2_second_company.py
```

The company is in `tests/fixtures/second_company.py`: `data()` gives the tables, `export()` the portal's file, `ERRORS`
the hidden errors, and `truth()` the right numbers.

## The switches used

New with this example: `KRUSGRAPH_LINK_CHECK`, `KRUSGRAPH_OWN_MASTERS` and `KRUSGRAPH_ROW_CHECKS`. From before:
`KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_CARD_MASTERS`, `KRUSGRAPH_CONCEPT_MASTERS`, `KRUSGRAPH_ID_CHECKS`,
`KRUSGRAPH_PLAN_MATCHES`, `KRUSGRAPH_DB_EXPORT` and `KRUSGRAPH_REPORT_AMOUNTS`. Each is described in [OPERATIONS.md](OPERATIONS.md).

SAP is a trademark of SAP SE; Dynamics 365, SQL Server, Microsoft Fabric and Power BI are trademarks of Microsoft.
Krusgraph is independent of them.
