# Grain and keys

## Grain: what one row is

- The grain of a table is what one row stands for: one sales order, one order item, one schedule line of one item, one
  version of one subscription. Say it in one sentence before you join the table to anything.
- The key is the grain written as columns. If you cannot name the key, the grain is not known yet.
- One table can hold several kinds of rows at the same grain. SAP's VBAK holds orders, quotations, contracts and
  returns; a document type column tells them apart. Filter to the kind you mean before you sum.
- A table with versions (a Younium subscription version, a validity period in a master table) has one row per version.
  Pick the version valid on a date before you join, or every version counts.

## A key is a claim until it is counted

- A key holds when no two rows share its values and none of its columns is empty. Count both before you rely on it.
- A column name suggests a key (`id`, `customer_id`, `VBELN`); it does not prove one. Documentation proves what the
  vendor intends, not what a given landing kept: an extract can drop columns, duplicate rows or keep deleted rows.
- An empty key value is not a key. A row without one cannot be joined safely and should be set aside and counted.

## Composite keys and the client column

- Many ERP keys have several columns. In SAP, an accounting document number (BELNR) is unique only within company
  code and fiscal year, so BKPF's key is MANDT + BUKRS + BELNR + GJAHR.
- In SAP's client-specific tables the client column is the first key column: MANDT in most tables, CLIENT in the
  business partner tables, RCLNT in the universal journal. Join on it like any other key column. A landing with one
  client still carries it; a landing with several needs it.
- A join on part of a composite key matches several rows per reference and multiplies amounts.
- Business Central tables that come from a per-company export can carry a company column next to the key; treat it as
  part of the key in the same way.

## Business keys and system keys

- A business key is the number people use: the order number, the customer number. A system key is an id the system or
  the warehouse assigns: a Dataverse GUID, an 18-character Salesforce record id, a warehouse surrogate key.
- Dataverse and Salesforce relate their tables on system ids. The number a person sees (an account number) is another
  column and is not guaranteed unique.
- In a star schema, keep the business key next to any surrogate key so that a row can be traced back to its source.

## The same number in two systems

An identifier that appears in two systems is the same key only after the formats are compared:

- **Leading zeros.** SAP stores numeric document, customer and material numbers as text, right-aligned with leading
  zeros (`0000012345`). Another system may store `12345`.
- **Length and case.** Salesforce shows record ids as 15 case-sensitive characters in its user interface and returns
  18 case-safe characters through its API; the 15-character form is the 18-character id without its last three
  characters.
- **Spaces and case** in text keys.

Compare the formats on a few rows, then count how many references find a match in each form before choosing one.
