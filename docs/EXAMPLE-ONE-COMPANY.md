# One company through the whole path: an example

Follow one invented company, Alpha AB, from its source systems to checked numbers. Seven errors are hidden in its data.
This page shows which steps find them, what Krusgraph says in its own words, and what it leaves to a person.

**Synthetic.** Alpha AB, its customers, suppliers, numbers, accounts and amounts are made up. No number was looked up
in a register.

**Not run in Fabric.** Everything here ran on a developer's machine: the rows are in SQLite, and the drafted SQL ran
there. No lakehouse, notebook, semantic model or report was created. The known answer was written down before any tool
was run, and `tests/test_e2e1_one_company.py` checks this page's numbers on every change.

**Behind switches.** The sources and checks below are off by default. An operator turns them on; the list is
[at the end](#the-switches-used).

## The company

Alpha AB sells workshop goods to twelve customers and buys from five suppliers.

| Where | What is there |
| --- | --- |
| Business Central (`bc`) | Customers, suppliers, items, 14 orders with 28 lines, the general ledger |
| Fortnox (`fortnox`) | Customer invoices 1001 to 1014, supplier invoices, and the payments booked on them |
| Salesforce (`crm`) | 13 accounts (two of them prospects) and 14 opportunities |
| Bank files (`bank`) | One BgMax file, one camt.054 notification and one camt.053 statement |
| Peppol (`peppol`) | Five e-invoices and one credit note from four suppliers |
| SIE 4 (`sie`) | The bookkeeping, as exported for the auditor |
| Registers (`ref`) | Extracts from GLEIF and the Norwegian Enhetsregisteret |

The same customer has a different number in each system, and often a different spelling: *Bravo Bygg AB* is
*Bravo Bygg* in Fortnox, and *Hotel Textil AB* is *Hotell Textil AB* in Salesforce.

## The seven hidden errors, and what finds them

| What was hidden | Found by | What Krusgraph says |
| --- | --- | --- |
| A supplier has a new bankgiro number in one system only | The supplier match | "1 supplier with the same organisation number has one bankgiro number in Business Central and another in Fortnox: ask the supplier, on a telephone number you already had, which is right before you pay" |
| A payment is booked on the wrong invoice | The payment match, PR6 | "750.00 is booked on invoice 1008; the bank's reference says it was paid for invoice 1007" |
| One customer has two cards in Fortnox | The customer match | "1 Business Central customer matches more than one Fortnox customer: never joined." |
| An order line points at an order that does not exist | The check of the links | "1 of 28 rows (3.6%) point at nothing" |
| The SIE file lacks one voucher | The SIE file against the ledger, L7 | Voucher A29 is not in the file; accounts 1930 and 6570 differ by 450.00 |
| Two credit notes | The payment match, PR8 | "1002 is paid 200.00 short, and credit note 1014 has the same amount; ask whether it is for this invoice" |
| A customer is marked bankrupt in a register | The register's evidence on the customer match | "2 of 2 bc.CUSTOMER values looked up are in the register (1 BANKRUPT, 1 REGISTERED)", and the row by its key: "BANKRUPT, 1 bc.CUSTOMER row by key: NO 10010." |

## Step by step

### 1. Plan how the data gets in

`ingest_plan_draft` takes the need in a sentence and the systems by name. It answers with the tables to fetch, the route
for each system and who does what first. A plan covers six systems. When more are named, the answer lists the ones left
out and says how to ask for them.

**Next:** land the data, one schema per system.

### 2. Read the tables together

`plan_backend` reads the seven schemas as one plan (`bc+fortnox+crm+bank+peppol+sie+ref`): 37 tables, 36 of them with a
key, and 28 links inside the systems. Each link names the rule that gave it, for example "Fortnox pack". The table without a
key is GLEIF's list of parent companies, which has no single number per row.

In the three business systems the plan draws seven links. All seven are right and none is missing.

**Next:** count the keys and links against the rows.

### 3. Count against the rows

`validate_plan` finds one broken link: one order line whose order is not there. It counts the line and names the link; in
the known answer it is the line for order 101099.

**Next:** decide about that line in the order system. Krusgraph changes no source data.

### 4. Find the same customer, item and supplier

The Check step of the Krusgraph item counts these matches and offers the sound ones for you to accept. With
`KRUSGRAPH_PLAN_MATCHES` on, `validate_plan` lists them too:

```text
11 of 11 Fortnox customers found in Business Central (100 %), by an official identifier. Accept is offered.
10 of 10 Salesforce customers found in Business Central (100 %), by customer number. Accept is offered.
5 of 5 Fortnox products found in Business Central (100 %), by GTIN. Accept is offered.
0 of 10 Salesforce customers found in Fortnox (0 %), by customer number. A finding, not a link.
9 of 11 Fortnox customers found in Business Central (82 %), by name. For your review.
```

The fourth line is right: Salesforce holds Business Central's customer numbers, and Fortnox has its own.

After every offered match is accepted, the joined pairs are compared with the known answer:

| | Pairs that are the same | Joined | Right | Wrong | Missed |
| --- | --- | --- | --- | --- | --- |
| Customers | 32 | 28 | 28 | 0 | 4 |
| Products | 15 | 15 | 15 | 0 | 0 |
| Suppliers | 13 | 13 | 13 | 0 | 0 |

The four missed pairs are two rows. One is the second Fortnox card, which is left apart until someone merges the cards. The
other is a Salesforce account with no customer number and a misspelled name; the web address puts it in the list for
review.

**Next:** go through the review list, then accept.

### 5. Match the bank's payments to the invoices

The bank sends four payments twice, in the notification and in the statement. They are read once.

| Customer invoices | Count |
| --- | --- |
| Paid in full | 9 |
| Paid in part (1002, less its credit note) | 1 |
| No payment found (1008, 1012, 1013) | 3 |
| Credit note (1014) | 1 |

The bank received 28,993.75. The supplier side adds up to 7,125.00 paid out, from the Peppol files and from Fortnox alike.

**Next:** the person who keeps the books moves the 750.00 from invoice 1008 to 1007.

### 6. Compare the SIE file with the ledger

On its own the file is sound: every voucher balances and the closing balances agree. Only against the ledger is the gap
seen, because the missing voucher is absent from both sides of the file's own sums.

**Next:** ask for a new export.

### 7. Build the shared customer, and check the totals

The gold draft gives one customer table for all systems, and carries its key to the orders, the invoices and the
opportunities. The drafted SQL gives these totals:

| Total | Known answer | From the drafted SQL |
| --- | --- | --- |
| Invoiced, excluding VAT | 28,590.00 | 28,590.00 |
| Ordered | 29,485.00 | 29,485.00 |
| Won in Salesforce | 28,095.00 | 28,095.00 |
| Invoiced per customer | ten customers | Nine agree. The tenth is 360.00 short, which is on its second Fortnox card |

The orphaned order line, 240.00, is not in the order total. It has no order and so no customer.

**Next:** the dry run for the semantic model, the report and the ontology.

### 8. The semantic model, the ontology and the data dictionary

These were drafted from the same plan and read, not opened in Fabric or Power BI. A credit note's amounts are positive in
a Peppol file, so the model's sums multiply them by -1: the six Peppol documents add up to 8,925.00. With 37 tables the
drafts are longer than one answer, so name the tables you want.

The report draft is only a start. By default it draws row counts, units and one table for Business Central, Fortnox,
Peppol and SIE, and nothing for the bank files and Salesforce: it picks one amount only when a fact table has a date or a
master to put it against, and it does not choose between several. With `KRUSGRAPH_REPORT_AMOUNTS` on, the draft gets a page
named "Amounts". Its figures, worked out from the drafted DAX over Alpha AB's rows (not in Power BI):

| On the page | Known answer | From the drafted measure |
| --- | --- | --- |
| Fortnox invoices, excluding VAT, credit notes taken away | 28,590.00 | 28,590.00 |
| Fortnox payments received | 28,993.75 | 28,993.75 |
| Fortnox payments to suppliers | 7,125.00 | 7,125.00 |
| Business Central order lines | 29,485.00 | 29,485.00 for the orders' currency; no figure until it is chosen, see below |
| Salesforce, stage Closed Won | 28,095.00 | 28,095.00 |
| Peppol invoices and credit notes, including VAT | 8,925.00 | 8,925.00 |

- **Business Central:** the currency is on the order. One line (240.00) has no order, so its currency is not known, and
  the card is empty until you choose a currency. A mixed total is never shown.
- **The ledger and the SIE file:** a ledger sums to zero, so the page has a table per account and no total.
- **The bank files:** the camt.053, camt.054 and BgMax files hold the same bookings, so the page has a table per file and
  never one total.
- **Peppol:** a document has several amounts (with and without VAT, to pay). The page shows them side by side and says
  that you choose.

## What the example does not show

- It is one small company with tidy data. Real data has more spellings, missing numbers and old rows.
- It is only one example. [A second company](EXAMPLE-SECOND-COMPANY.md), built to be different, shows where the rules did
  not hold.
- It has not been run in Fabric, on Spark or on the SQL analytics endpoint.
- The Fortnox field names come from a third-party copy of its API description
  ([NORDIC-PACK.md](NORDIC-PACK.md)).
- A payment that is in both a BgMax file and a camt.054 file is still counted twice. The two files share no reference
  that says it is one payment. Load one of them.
- The comparison with the ledger, the payment match and the changed bankgiro are findings for a person. Nothing is
  corrected.

## Run it yourself

```bash
python -m pytest -q tests/test_e2e1_one_company.py
```

The company is in `tests/fixtures/one_company.py`: `data()` gives the tables, `files()` the bank, Peppol and SIE files,
`ERRORS` the hidden errors, and `truth()` the right numbers.

## The switches used

`KRUSGRAPH_INGEST_PLAN`, `KRUSGRAPH_CARD_MASTERS`, `KRUSGRAPH_CONCEPT_MASTERS`, `KRUSGRAPH_FORTNOX_PAYMENTS`,
`KRUSGRAPH_BANK_FILES`, `KRUSGRAPH_PAYMENT_REFS`, `KRUSGRAPH_PEPPOL`, `KRUSGRAPH_SIE4`, `KRUSGRAPH_ID_CHECKS`,
`KRUSGRAPH_REGISTERS`, for step 4's list in the chat `KRUSGRAPH_PLAN_MATCHES` and, for step 8's page,
`KRUSGRAPH_REPORT_AMOUNTS`. Each is described in [OPERATIONS.md](OPERATIONS.md).

Business Central, Dynamics 365, Microsoft Fabric and Power BI are trademarks of Microsoft; Fortnox and Salesforce are
trademarks of their owners. Krusgraph is independent of them.
