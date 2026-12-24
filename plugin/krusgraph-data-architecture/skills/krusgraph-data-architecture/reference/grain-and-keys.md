# Grain and keys

## Grain: what one row is

- The grain of a table is what one row stands for: one sales order, one order item, one schedule line of one item, one
  version of one subscription. Say it in one sentence before you join the table to anything.
- The key is the grain written as columns. If you cannot name the key, the grain is not known yet.
- One table can hold several kinds of rows at the same grain. SAP's VBAK holds orders, quotations, contracts and
  returns; a document type column tells them apart (`sap-order-to-cash.md`, table VBAK). Filter to the kind you mean
  before you sum.
- A table with versions (a Younium subscription version, a validity period in a master table) has one row per version.
  Pick the version valid on a date before you join, or every version counts (`younium.md`, trap
  `subscription_versions`; `sap-finance.md`, trap `time_dependent`).
- A table can keep rows that are no longer live: a deletion flag, a deleted-rows marker the extract adds, a draft or
  cancelled status. They have a key like any other row and are counted and summed unless they are filtered out. Ask
  which rows are live before the first count (`sap-procure-to-pay.md`, trap `deleted_items`; `salesforce.md`, trap
  `sf_deleted_rows`; `dynamics365-dataverse.md`, trap `dv_soft_delete`).

## A key is a claim until it is counted

- A key holds when no two rows share its values and none of its columns is empty. Count both before you rely on it.
- A column name suggests a key (`id`, `customer_id`, `VBELN`); it does not prove one. Documentation proves what the
  vendor intends, not what a given landing kept: an extract can drop columns, duplicate rows or keep deleted rows.
- An empty key value is not a key. A row without one cannot be joined safely and should be set aside and counted.
- A key can be unique today and not tomorrow. An extract that appends changes keeps one row per change of a record;
  a number range that restarts each year repeats numbers (`sap-procure-to-pay.md`, trap `fiscal_year_key`). Count the
  key on the whole table, not on a sample or on one period.
- A key column that is text can differ only by trailing spaces or case. Two such values are two keys to one engine
  and one key to another. Count the key after trimming as well, and say which form is the key.

## A table without a key

- Some tables have no key: a log of events, a staging table, an export with repeated rows. No column or set of columns
  is unique, and two identical rows can be two real events.
- A table without a key can point at other tables (the event's customer), and it can be filtered and counted. Nothing
  can point at it, and it is never the "one" side of a join.
- Do not make a key for it by removing repeated rows unless a person who knows the source says the repeats are
  copies. Count its rows as they are.

## Same name, different thing

- The same name in two tables is not a link. `id`, `name`, `code`, `status`, `type` and `date` are columns of many
  tables and mean something different in each. Joining two tables on a shared `name` or `id` joins unrelated rows.
- A reference column does not have to carry the name of the key it points at. A table's key can be a plain `id`
  while the column that points at it is named after the table; a role column (ship-to, bill-to, payer) points at a
  key with another name (a partner number, a location number). Find the link by what the column holds, and count it.
- When a filter or a label comes from a column whose name several tables share, say which table's column is meant.

## Composite keys and the client column

- Many ERP keys have several columns. In SAP, an accounting document number (BELNR) is unique only within company
  code and fiscal year, so BKPF's key is MANDT + BUKRS + BELNR + GJAHR (`sap-finance.md`, table BKPF).
- In SAP's client-specific tables the client column is the first key column: MANDT in most tables, CLIENT in the
  business partner tables, RCLNT in the universal journal (`sap-finance.md`, trap `client_name`;
  `sap-business-partner.md`, trap `bp_client`). Join on it like any other key column. A landing with one client still
  carries it; a landing with several needs it.
- A join on part of a composite key matches several rows per reference and multiplies amounts.
- A composite key with an empty part is not a key value. In SQL a `NULL` equals nothing, so an inner join drops a
  row with a `NULL` part without a message; count rows with any empty part before joining.
- Business Central tables that come from a per-company export can carry a company column next to the key; treat it as
  part of the key in the same way (`dynamics365-business-central.md`, trap `bc_company_scope`).

## Business keys and system keys

- A business key is the number people use: the order number, the customer number. A system key is an id the system or
  the warehouse assigns: a Dataverse GUID, an 18-character Salesforce record id, a warehouse surrogate key.
- Dataverse and Salesforce relate their tables on system ids. The number a person sees (an account number) is another
  column and is not guaranteed unique.
- In a star schema, keep the business key next to any surrogate key so that a row can be traced back to its source.

## The same number in two systems

An identifier that appears in two systems is the same key only after the formats are compared:

- **Leading zeros.** SAP stores numeric document, customer and material numbers as text, right-aligned with leading
  zeros (`0000012345`). Another system may store `12345` (`sap-order-to-cash.md`, trap `leading_zeros`).
- **Length and case.** Salesforce shows record ids as 15 case-sensitive characters in its user interface and returns
  18 case-safe characters through its API; the 15-character form is the 18-character id without its last three
  characters (`salesforce.md`, trap `sf_id_length`).
- **Spaces and case** in text keys.
- **Data type.** A number in one system and text in the other compare as equal in some engines and fail or convert
  silently in others. Cast both sides to one type, on purpose.

Compare the formats on a few rows, then count how many references find a match in each form before choosing one.

## Where the system statements come from

The SAP, Salesforce, Dynamics 365 and Younium statements above are examples. Each is written out, with its public
source and whether that source was opened, in the system file and under the table or trap named in brackets. Like
every statement in those files it is a candidate to count on the rows.
