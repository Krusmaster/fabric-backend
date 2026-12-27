> 2026-12-27, round XDP1 (docs/XSYS1-DESIGN.md, row XL7 of section 3.10).

# Two data products across systems: Customer 360 and Quote to cash

Krusgraph already finds the same customer across systems (MLC and MLC2, [MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md))
and the links between two systems' documents (DL1 and DL2). Round XDP1 builds two data products from what those
rounds build. It adds no new match rule and no new link rule.

The products are behind the operator switch **`KRUSGRAPH_CROSS_PRODUCTS`**, off by default. Off, every plan, demo,
golden file and answer is byte for byte as before. On, they are built only when a person has accepted a customer link
in Decide. Without an accepted customer link nothing is built and each system stays apart.

The code is in `fabric_backend/cross_products.py`. The tests are in `tests/test_xdp1_cross_products.py`, and the golden
answers on the extended demo are in `tests/golden/xdp1_*.json`.

## More facts under the shared customer

With the switch on, these documents are re-keyed to `customer_key` in gold (`gold.fact_<schema>_<table>`), the same way
the orders are. The SQL and the checks are the same as for the orders. The names come from the packs and the demo:

| System | Table | Concept | Points at the customer by |
| --- | --- | --- | --- |
| Dynamics 365 (Dataverse) | `incident` | case | `customerid` |
| Dynamics 365 (Dataverse) | `invoice` | invoice | `customerid` |
| Salesforce | `Order` | order | `AccountId` |
| Salesforce | `Case` | case | `AccountId` |
| SAP | `VBRK` | invoice | `MANDT` + `KUNAG` |
| Business Central | `SALES_INVOICE_HEADER` | invoice | `SELL_TO_CUSTOMER_NO` |

Dataverse's `customerid` can name an account or a contact. A case or an invoice of a contact finds no account and
keeps an empty `customer_key`. No invoice table is added for Infor M3 or Oracle E-Business Suite, because neither a
pack nor the demo names one.

## Customer 360

`gold.customer_360` holds one row per customer, system, table and currency, with:

- `documents`: the orders, invoices or cases;
- `open_documents`: only where the table has a status column whose values were read. For Dataverse that is
  `statecode`, read on Microsoft Learn's Dataverse table reference (ms.date 2026-09-18): `salesorder` 0 Active and
  1 Submitted are open, 2 Canceled is left out; `incident` 0 Active is open; `invoice` 3 Canceled is left out.
  Salesforce's case status values were not read, so open cases are not counted for Salesforce;
- `amount`: the table's own amount, or the sum of its lines' amounts (Infor M3, Oracle E-Business Suite), once per
  header.

## Quote to cash

Three facts, each with its own rows, over two shared dimensions (`gold.dim_customer` and `gold.q2c_period`, year and
month as `YYYYMM`):

- `gold.q2c_won`: the won opportunities (Salesforce `IsWon` when the rows have it, else the stage named
  `Closed Won`, which is the name the demo uses; an org names its own stages);
- `gold.q2c_ordered`: the orders of every system;
- `gold.q2c_invoiced`: the invoices.

Each row carries its `document_key` in the same form the bridges write it. On `q2c_ordered` and `q2c_invoiced` the
column `row_link` names the accepted bridge that reaches the document, and `pairs` says how many documents of the
other side it pairs with. One document is one row, even when it is in several pairs.

## Row link, or same customer and period

The dry run, the gold notebook and the data agent keep two things apart:

- **Row link** ("this opportunity became this order"): an accepted document link. Its bridge says which document
  became which, and the dry run gives the counts the person accepted at Check.
- **Same customer and period**: two stages that no accepted bridge joins are compared by customer and month only.
  The text says that this is not evidence that one became the other.

Krusgraph never says a row link that was not counted. With no accepted document link the dry run says "No row link".

## What must not be added

No measure adds across systems. A CRM order and the ERP order made from it are one sale held twice, and the systems'
currencies differ. Every measure of the two products is one system's table. Each one filters `source_table`. Every
column of the product tables is `summarizeBy: none`, so a visual does not sum them by itself.

An amount whose table has a currency column keeps its plain sum only when rule C1 ([CODE-LISTS.md](CODE-LISTS.md),
`KRUSGRAPH_CODE_LISTS`) counted exactly one currency in ISO 4217 for that column. Otherwise the measure has a value
only where the rows in the filter share one currency (`HASONEVALUE`). In gold, `customer_360` groups by currency, so a
row never holds two currencies.

The data agent's instructions name these measures per concept, and say when it may call a document a row link.

## The extended demo

`multi_system_demo.tables(products=True)` and `notebook_source(products=True)` add three tables to the four-system
demo: `d365.incident`, `d365.invoice` and `sfdc.Case`. They are made from the rows that are already there, with no
random draw, so no other row changes. On that demo, with every customer link and the one document link that holds
accepted:

- `customer_360` has 173 rows: 40 Dynamics 365 orders, 24 invoices (3 Canceled left out), 66 cases (22 open; the two
  cases of a contact have no customer), 18 Salesforce orders, 40 Salesforce cases, 65 Infor M3 orders and 50
  E-Business Suite orders;
- `q2c_won` has 10 rows, `q2c_ordered` 173 and `q2c_invoiced` 24, over 11 periods;
- the bridge `link_sfdc_order_m3_order` gives 15 Salesforce orders and 15 Infor M3 orders a row link. Won to ordered
  and ordered to invoiced are the same customer and period only.

## Not yet tried

Nothing here has run in Fabric ([LIVE-TEST.md](LIVE-TEST.md)). The gold SQL runs in SQLite in the tests. It has not
run in Spark. The model and its measures have not been opened in Power BI.
