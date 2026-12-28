> 2026-12-27, round PAYREF1.

# Payments matched to invoices by their references

Round BANK1 lands bank files (camt.053, camt.054, pain.001, BgMax) as six tables ([BANK-FILES.md](BANK-FILES.md)), and
round PEPPOL1 reads e-invoices with their payment reference, PaymentID, business term BT-83 ([PEPPOL.md](PEPPOL.md)).
Round PAYREF1 matches the bank's payments to invoices by the references both carry. Each match comes with its rule,
the amount difference and a status.

The match is behind the operator switch **`KRUSGRAPH_PAYMENT_REFS`**, off by default. Off, every plan, demo, golden
file and answer is byte for byte as before. The tests show this with sha256, also with `KRUSGRAPH_BANK_FILES`,
`KRUSGRAPH_PEPPOL`, `KRUSGRAPH_ID_CHECKS` and `KRUSGRAPH_CONCEPT_MASTERS` on. On, an ingest plan with a bank card
(`bank_iso20022` or `bgmax`) gets a `payment_references` part: the rules, the findings and a draft of the gold views.
No tool is added and the tools listing does not change.

The code is in `fabric_backend/payment_refs.py` and the tests are in `tests/test_payref1_payment_refs.py`.

## The rules

There is no AI and no fuzzy matching. Each value gets a fixed normalisation, and then the values are compared for
equality.

| Rule | What is compared | What it is |
| --- | --- | --- |
| D3, structured reference | The payment's structured creditor reference (camt `RmtInf/Strd/CdtrRefInf/Ref`, or a BgMax reference in positions 13-37) against the invoice's payment reference. Both are trimmed, put in upper case and have their spaces removed. The payment's reference must pass its check digit: an OCR (2 to 25 digits) by Luhn mod 10, which is `id_checks.luhn_valid` from round IDCHK1, and an RF reference by ISO 11649 mod 97 | A candidate link, counted against the rows. A person accepts it |
| D4, invoice number in free text | The invoice number as a whole word in the payment's free text: camt `RmtInf/Ustrd`, the BgMax information records (type 25) and `RmtInf/Strd/RfrdDocInf/Nb`. The amount and the currency must also be the invoice's. The number must have at least 4 characters. Both sides are put in upper case and the characters `, ; : . / # - ( )`, tab and line break are read as spaces | For review only. A rule never accepts it |

D3 and D4 sit next to rules D0 and D1 of `document_links.py`, which link two systems' documents by a column (see
[XSYS1-DESIGN.md](XSYS1-DESIGN.md), section 3.4). D0 and D1 compare a column; D3 and D4 link one payment row to one
invoice row. D4 is read only for a payment that D3 links to no invoice.

A reference whose check digit fails is never compared with an invoice. This holds even when an invoice holds the same
wrong digits. Such a payment can still come up for review under D4, through its text.

**Accept.** Krusgraph offers Accept for D3 as a whole by document_links' bar. At least 95 % of the references whose
check digit holds must find exactly one invoice, and at least 10 distinct references must be found (`offer()`). Nothing
is accepted by the rule itself, and D4 is never offered.

## What a payment and an invoice are

- **Payments** come from BANK1's tables, one per transaction detail. For `direction="in"` (the default), a payment is
  an entry with a positive signed amount in a camt.053, camt.054 or BgMax file. For `direction="out"`, it is an entry
  with a negative signed amount in a camt.053 or camt.054 file. A pain.001 order is an instruction, not a payment, so
  it is not read. The amount is the transaction's own amount, or the entry's when the entry has exactly one transaction
  detail. Otherwise the amount is unknown, and the status says so.
- **Invoices** are rows with the columns `INVOICE_SYSTEM`, `INVOICE_KEY`, `INVOICE_NUMBER`, `PAYMENT_REFERENCE`,
  `AMOUNT` and `CURRENCY`. Two mappings are included:
  - Peppol (`peppol_invoices`, `invoice_sql("peppol")`): `PEPPOL_INVOICE` with `PAYMENT_ID` (BT-83) and
    `PAYABLE_AMOUNT` (BT-115). The key is the seller's endpoint and the invoice number. Credit notes are left out.
  - Fortnox (`fortnox_invoices`, `invoice_sql("fortnox")`): `invoices` with `OCR`, `DocumentNumber` and `Total`. These
    are the column names in FNX2's `PAYMENT_REFERENCES`, and FNX2 read them in a third-party copy of Fortnox's API
    document, so they are unverified. The currency is the invoice's `Currency`. When that column is missing, the
    person states the currency; Krusgraph never guesses it.
- **Bookings** are rows with the columns `INVOICE_SYSTEM`, `INVOICE_KEY` and `AMOUNT`. Each one is a payment the books
  record against an invoice. `fortnox_bookings` maps Fortnox's `invoicepayments`, where `InvoiceNumber` is compared as
  text with the invoice's `DocumentNumber`.

An OCR is unique per creditor, not across companies. Read the invoices of the one company that owns the bank account,
with one invoice view per company. When one reference finds more than one invoice, the rows are marked `ambiguous` and
never linked.

## Statuses and findings

Each row of the gold view has a status:

| Status | Meaning |
| --- | --- |
| `matched` | D3. One payment for one invoice, with the same amount and currency |
| `paid_in_parts` | D3. Several payments for one invoice that add up to its amount |
| `partly_paid` | D3. The payments add up to less than the invoice (`AMOUNT_DIFFERENCE` < 0) |
| `amount_differs` | D3. The payments add up to more than the invoice: paid twice, or meant for another invoice |
| `several_invoices` | D3. One payment carries several references, and its amount is their invoices' sum |
| `several_invoices_amount_differs` | D3. The same, but the amount is not the sum |
| `currency_differs` | D3. The payment and the invoice are in different currencies |
| `amount_unknown` | D3. The payment's amount, or the invoice's, is not known |
| `ambiguous` | D3. The reference finds more than one invoice; never linked |
| `check_digit_fails` | The payment's reference fails its check digit; never a match |
| `review` | D4. Found by the text, with the same amount and currency |
| `unmatched` | The payment has no row above |
| `unpaid` | No D3 or D4 row reaches the invoice |

`findings()` reports these on the rows:

| Finding | What |
| --- | --- |
| PR1 | The reference matches but the amount or currency differs: a partial payment, or a payment of the wrong invoice |
| PR2 | One payment for several invoices |
| PR3 | A reference whose check digit fails, on a payment or on an invoice: never a match |
| PR4 | A payment matched to no invoice. This includes ambiguous references, failed check digits and payments without a reference |
| PR5 | An invoice that no payment reaches |
| PR6 | The books and the bank disagree: a payment booked against another invoice than the one the bank's reference names |
| PR7 | One reference on more than one invoice: ambiguous, never linked |

PR6 is the case in FNX2's demo. A payment booked against the wrong invoice number still points at an invoice that
exists, so a link check on the ledger alone passes. Only the bank's OCR shows the mistake. For each invoice, PR6
compares what the books record with what the bank's references say it received.

## The gold views (a draft)

`gold_view_draft()` gives two views, in T-SQL (for the SQL analytics endpoint or a warehouse) and in Spark SQL:

- `gold.payment_invoice`: the invoice view over the named sources (`sources=("peppol", "fortnox")`);
- `gold.payment_invoice_match`: one row per pair or finding, with the columns `PAYMENT_KEY`, `REF_NO`, `REFERENCE`,
  `REFERENCE_FORM`, `CHECK_RESULT`, `INVOICE_SYSTEM`, `INVOICE_KEY`, `MATCH_RULE`, `PAYMENT_AMOUNT`, `INVOICE_AMOUNT`,
  `CURRENCY`, `AMOUNT_DIFFERENCE` and `STATUS`.

The check digits are computed in the SQL itself, with the same position-in-an-alphabet steps that
`id_checks.steps` uses, so RF references are checked too (BANK1 leaves them `not_checked`). The tests run both dialects
in SQLite on the demo and on two other sets, and the rows equal what `match()` gives in Python. It is a draft: nothing
is created and nothing runs. PR6 (the bookings) is computed in Python only, with no SQL yet.

### How long the statement is, and which limits are documented

The match view is about 14,800 characters in each dialect (155,000 before round REPAMT1, when the check digits had one
branch per length). The reference is now written as one string of digits, right-aligned with leading zeros to a fixed
width, so each position has one fixed weight; leading zeros change neither a Luhn sum nor a remainder mod 97. The rows
are the same (`tests/test_payref1_payment_refs.py`, with references of every length against Python's own check).

What Microsoft Learn says (read 27 December 2026):

- [Limitations of Fabric Data Warehouse](https://learn.microsoft.com/en-us/fabric/data-warehouse/limitations) and
  [T-SQL surface area](https://learn.microsoft.com/en-us/fabric/data-warehouse/tsql-surface-area), which cover the
  warehouse and the SQL analytics endpoint, name no limit on the length of a statement or a view.
- [SQL Server's maximum capacity](https://learn.microsoft.com/en-us/sql/sql-server/maximum-capacity-specifications-for-sql-server)
  is 65,536 times the network packet size for one batch (4 KB by default, so 256 MB), and 32 nested subqueries.
  [Synapse dedicated SQL pool](https://learn.microsoft.com/en-us/azure/synapse-analytics/sql-data-warehouse/sql-data-warehouse-service-capacity-limits)
  has the same batch size. Neither page says that it applies to Fabric.
- One expression can hold 65,535 constants and identifiers, counted after views and derived columns are expanded
  ([error 8632](https://learn.microsoft.com/en-us/sql/relational-databases/errors-events/mssqlserver-8632-database-engine-error)).
  Counted from the text, the check digit's expression has 400 of them (13,400 before), and about 17,000 if every
  derived column in it is expanded (21,800 before).

So the length was within the limits that are documented, for SQL Server and Synapse. What it did not fit was one answer
of the hosted server (60,000 characters), which named the view by its digest instead. Now the ingest plan carries the
T-SQL in full, and the Spark SQL too when there is room. The views have not been created in Fabric.

Spark had a limit of its own. It writes a derived column out at every place that reads it, and the check digits read one
column at 73 places. On a local Spark with 1 GB, planning the view took two minutes for a handful of rows, or ran out of
memory. Since round DRAFTSUM1 the digits are worked out once per reference in a window, and the sums per payment and per
invoice are windows instead of joins. The rows are the same. Spark's optimised plan went from 7.6 million characters of
expressions to 0.24 million (`tests/test_spark_notebooks.py` holds it under 1 million). It has not been run in Fabric.

## The demo

`demo()` reads one synthetic camt.054 file of an invented company's account (Alpha AB, with a fictitious IBAN under
bank code 999). It matches the file against the company's invoices 1001-1010 in Fortnox's shape, each with an OCR that
is the invoice number plus its Luhn digit, and one Peppol invoice in EUR with an RF reference. The planted cases:

- 1001 is paid as invoiced: `matched`.
- The payment meant for 1004 (its OCR 10041 and its amount) is booked against 1003. The bank's reference matches 1004,
  1003 stays `unpaid`, and PR6 names both invoices.
- 1005 is paid in two parts that add up (`paid_in_parts`). 1006 is paid in part (`partly_paid`, -2500.00).
- One payment carries the OCRs of 1007 and 1008: `several_invoices`, PR2.
- 1009's OCR has a wrong check digit: `check_digit_fails` and PR3. The text "Faktura 1009" with the right amount puts
  the payment up for review under D4.
- The RF reference in euro matches the Peppol invoice.
- A payment without a reference, and one whose OCR is valid but held by no invoice, are `unmatched` (PR4). 1010 is
  `unpaid` (PR5).

BANK1's demo against PEPPOL1's demo shows PR7: the four Peppol invoices of four sellers share one PaymentID, so the
payment with that OCR is ambiguous and links to none of them.

## Not yet tried live

No step has run in Fabric. These are untried: the views in a warehouse or the SQL analytics endpoint, the views in
Spark on Fabric, real bank files, a real Peppol PaymentID, and Fortnox's real column names. The test checks the
Fortnox mapping against FNX2's `PAYMENT_REFERENCES` and its demo.

## Open questions

- Should D3 use document_links' bar (95 % and 10 distinct) as a whole, or should each pair with a holding check digit
  be offered on its own?
- BANK-FILES.md section 7 named the pain.001 order to statement pair "D4". PAYREF1 uses D4 for the invoice number in
  the free text, and that pair is not built yet.
- A KID with a mod 11 check digit (Norway) fails the mod 10 check and is reported under PR3. Should mod 11 be read as
  well?
- Should PR6 get its own gold view, or stay in Python?

## Added in round DRAFTSUM1 (28 December 2026)

A payment can be in a BgMax file and in a camt.054 file (or on the camt.053 statement), and was counted from both. Now:

| What the two files say | What happens |
| --- | --- |
| The camt entry has one detail, and its `AcctSvcrRef` is the serial number of exactly one BgMax payment with the same booking day, currency and amount | The camt entry is left out and counted in `counts.read_twice`. BgMax is kept, because it has every reference of the payment |
| The same booking day, currency and amount as one BgMax payment, and the same payment reference, or none on one of the two | **PR9:** both are still counted. `counts.maybe_read_twice` says how many, `maybe_read_twice` lists the pairs |
| The sum of a BgMax deposit of several payments, on the same day and in the same currency | **PR9**, as above |
| Anything else, such as another reference | Two payments |

The same day and amount alone never removes a row: two customers can pay the same amount on one day. The gold view draft
does the same, and has one more SELECT (`maybe_read_twice`, T-SQL and Spark SQL) that lists the pairs for a person to look at.

Not confirmed: whether a bank writes the BgMax serial number in `AcctSvcrRef`. Bankgirot's manual and the banks' guides
could not be opened from where this was built. If a bank does not, its payments come under PR9. If PR9 lists many pairs,
load the account from one kind of file.

## Added in round E2E1 (27 December 2026)

One synthetic company followed through every source ([EXAMPLE-ONE-COMPANY.md](EXAMPLE-ONE-COMPANY.md)) showed four gaps:

- **One booking in two files is read once.** A camt.053 entry is left out when a camt.054 has an entry with the same
  account, bank reference (`AcctSvcrRef`), booking date, currency and signed amount, and at least as many details; `counts.read_twice` says how many. BgMax beside a camt file:
  see DRAFTSUM1 above.
- **A credit note is no unpaid invoice.** An invoice with a negative amount has the status `credit_note`, and a negative
  amount is not matched to a payment.
- **PR8** lists the credit notes. When an invoice is short by exactly a credit note's amount, or a Peppol credit note
  names the invoice, `explains` says so. It is a question, not a booking.
- **PR6** has `in_words`: the amount, the invoice it is booked on and the invoice the bank's reference names.

Fortnox `supplierinvoices` are read too (`fortnox_supplier_invoices`), for payments out.
