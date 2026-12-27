# Migration report: Snowflake schema SALES to Fabric

Date: 2026-12-27. Plan `plan-083f5f6d7ee9`, schema fingerprint `sha256:70b49e771d92c401`. A dry run: Krusgraph created nothing and connected to no source.

## 1. Source

- Source: Snowflake, schema SALES: 5 tables, 4 views.
- Export: `sha256:fd21e4b90930c709e5f858d4e3adcc04d834290750940d32becb26a031f1d84d` (its rows as read).
- Fabric target: lakehouse.

## 2. Plan

Routes: mirroring 4, copy 1, rebuild 4.

| Object | Kind | Target | Route | How | Alternative | Read |
| --- | --- | --- | --- | --- | --- | --- |
| CUSTOMERS | table | Lakehouse Delta table | mirroring | Mirroring (Snowflake) | Copy job (full load, watermark incremental, CDC) | 2026-12-27 |
| EVENTS | table | Lakehouse Delta table | copy | Copy job (Snowflake source: full load, watermark incremental, CDC) | recreate where it is produced | 2026-12-27 |
| ORDER_LINES | table | Lakehouse Delta table | mirroring | Mirroring (Snowflake) | Copy job (full load, watermark incremental, CDC) | 2026-12-27 |
| ORDERS | table | Lakehouse Delta table | mirroring | Mirroring (Snowflake) | Copy job (full load, watermark incremental, CDC) | 2026-12-27 |
| PRODUCTS | table | Lakehouse Delta table | mirroring | Mirroring (Snowflake) | Copy job (full load, watermark incremental, CDC) | 2026-12-27 |
| V_LATEST_ORDER | view | view on the SQL analytics endpoint | rebuild | rebuild as a Fabric view from the translated SQL (SQL: translated by rule) | mirror its rows during the parallel run | 2026-12-27 |
| V_ORDER_MARGIN | view | view on the SQL analytics endpoint | rebuild | rebuild as a Fabric view from the translated SQL (SQL: manual) | mirror its rows during the parallel run | 2026-12-27 |
| V_PRODUCT_ATTRIBUTES | view | view on the SQL analytics endpoint (Lakehouse) | rebuild | rebuild as a Fabric view from the translated SQL (SQL: manual) | mirror its rows during the parallel run | 2026-12-27 |
| V_TOP_CUSTOMERS | view | view on the SQL analytics endpoint | rebuild | rebuild as a Fabric view from the translated SQL (SQL: translated by rule) | mirror its rows during the parallel run | 2026-12-27 |

Each row's page is in the JSON file (`plan.objects[].source`).

## 3. What mirroring does not carry

| What | Carried | Source | Read |
| --- | --- | --- | --- |
| managed tables | yes: rows replicated into OneLake as Delta/Parquet | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake | 2026-12-27 |
| Iceberg tables | yes, with a storage connection: the Iceberg metadata goes through shortcuts and OneLake shows the tables as Delta; the rows stay in the Iceberg storage | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake | 2026-12-27 |
| views and materialized views | their data, synced every 12 hours; the page says nothing about carrying the view definition (not stated): rebuild the logic in Fabric | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake | 2026-12-27 |
| external, transient, temporary and dynamic tables | no | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake | 2026-12-27 |
| more than 1,000 tables | no: at most 1,000 tables | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations | 2026-12-27 |
| row-level and column-level security (RLS, CLS) | no: 'Fabric doesn't replicate' them | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations | 2026-12-27 |
| other granular security | no: 'must be re-configured' in Fabric | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake | 2026-12-27 |
| primary, unique and foreign keys | not stated on the mirroring pages: Krusgraph takes them from the source's export, not from the mirrored database | https://learn.microsoft.com/en-us/fabric/mirroring/snowflake-limitations | 2026-12-27 |

Microsoft's own routes:

- Fabric Migration Assistant for Data Warehouse: covers Azure Synapse Analytics dedicated SQL pool, SQL Server and other SQL Database Engine platforms, and Teradata metadata (preview); Snowflake and Azure Databricks are not listed (https://learn.microsoft.com/en-us/fabric/data-warehouse/migration-assistant, read 2026-12-27).
- Fabric migration overview: no migration guide for Snowflake or Azure Databricks is listed (https://learn.microsoft.com/en-us/fabric/fundamentals/migration, read 2026-12-27).
- keys in Fabric: PRIMARY KEY, UNIQUE and FOREIGN KEY only as NOT ENFORCED, added with ALTER TABLE (https://learn.microsoft.com/en-us/fabric/data-warehouse/table-constraints, read 2026-12-27).

## 4. Declared keys and relationships against what was counted

Provenance: declared by metadata (Snowflake); the source does not enforce them. Status: no counted status in the plan's answer: each is not counted.

| Declared | Rule | Status | Counted |
| --- | --- | --- | --- |
| key of CUSTOMERS: CUSTOMER_ID (PRIMARY KEY) | Snowflake metadata | not counted | - |
| key of ORDER_LINES: ORDER_ID + LINE_NO (PRIMARY KEY) | Snowflake metadata | not counted | - |
| key of ORDERS: ORDER_ID (PRIMARY KEY) | Snowflake metadata | not counted | - |
| key of PRODUCTS: PRODUCT_ID (PRIMARY KEY) | Snowflake metadata | not counted | - |
| ORDER_LINES.ORDER_ID → ORDERS.ORDER_ID (FK_LINES_ORDER) | Snowflake metadata | not counted | - |
| ORDER_LINES.PRODUCT_ID → PRODUCTS.PRODUCT_ID (FK_LINES_PRODUCT) | Snowflake metadata | not counted | - |
| ORDERS.CUSTOMER_ID → CUSTOMERS.CUSTOMER_ID (FK_ORDERS_CUSTOMER) | Snowflake metadata | not counted | - |

Checks on the Fabric side (validate_plan, said apart from the status above): 3 of 4 keys unique, 1 of 3 relationships hold without orphans.

## 5. Decisions

Made:

- Fabric target: lakehouse: accepted (the plan's target argument)

Still open:

- key of CUSTOMERS: CUSTOMER_ID (Snowflake metadata): proposed
- key of ORDER_LINES: ORDER_ID + LINE_NO (Snowflake metadata): proposed
- key of ORDERS: ORDER_ID (Snowflake metadata): proposed
- key of PRODUCTS: PRODUCT_ID (Snowflake metadata): proposed
- ORDER_LINES.ORDER_ID → ORDERS.ORDER_ID (Snowflake metadata): proposed
- ORDER_LINES.PRODUCT_ID → PRODUCTS.PRODUCT_ID (Snowflake metadata): proposed
- ORDERS.CUSTOMER_ID → CUSTOMERS.CUSTOMER_ID (Snowflake metadata): proposed

## 6. Before and after

**4 difference(s).** counts and totals, not values: equal numbers do not prove that every value is equal (a row can change and another change back).

| Table | Rows before | Rows after | Totals before → after |
| --- | --- | --- | --- |
| customers | 3 | 3 | - |
| events | 2 | - | not on the after side |
| order_lines | 6 | 5 | quantity 12 → 11; line_amount 2100 → 1800 |
| orders | 4 | 4 | total_amount 2000 → 2000 |
| products | 3 | 3 | - |

| Link | Orphans before | Orphans after |
| --- | --- | --- |
| orders(customer_id)->customers | 1 | 1 |
| order_lines(order_id)->orders | 1 | 1 |
| order_lines(product_id)->products | 0 | 0 |

Differences:

- events: no count after (the table is not on that side, or the query was not run)
- order_lines: rows 6 before, 5 after (-1)
- order_lines.quantity: total 12 before, 11 after (-1)
- order_lines.line_amount: total 2100 before, 1800 after (-300)

## 7. Built in Fabric

Nothing built.

## 8. What a person does by hand

- EVENTS.PAYLOAD: VARIANT does not land as a plain column
- EVENTS.CREATED_AT: TIMESTAMP_TZ does not land as a plain column
- PRODUCTS.ATTRIBUTES: VARIANT does not land as a plain column
- V_PRODUCT_ATTRIBUTES.VALUE: VARIANT does not land as a plain column
- view V_ORDER_MARGIN: user-defined function MARGIN_PCT (line 2)
- view V_PRODUCT_ATTRIBUTES: FLATTEN (semi-structured to rows) (line 4)
- Snowflake RLS and CLS policies are not replicated by mirroring: reconfigure security in Fabric
- Set up the landing in Fabric (mirroring, a shortcut or a Copy job, as each object's route says); Krusgraph creates none of it.
- Run the source's counting query in Snowflake and keep its result (metric,value) for the before/after comparison.
- Read each declared key and link that is not counted, or that does not hold, and decide whether it is a rule here.

What Krusgraph does not do:

- connects to nothing: no Snowflake, Databricks or Fabric connection is opened by the plan; the files are the customer's exports
- creates nothing in Fabric: no mirrored database, Copy job, shortcut, table or view (dry run only)
- moves no rows; Fabric's mirroring or Copy job does, set up by a person
- translates no stored procedure, task, notebook, job, dbt model or dashboard; views only, by fixed rules
- applies no security: row access policies, masking, row filters and column masks are listed for a person
- counts prove counts: equal row counts, key counts and totals do not prove that every value is equal

To carry the decisions on, pass `review_arguments` (`keys`, `confirmed`) to the other tools, or the decisions to review_plan.
