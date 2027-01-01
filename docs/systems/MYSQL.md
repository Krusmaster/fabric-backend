<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/mysql.md: edit that file -->
# MySQL (a line-of-business or web database)

MySQL often sits behind a web shop or a website, and such databases often declare no links at all: the program keeps them in
order. That makes the names, and a count on the rows, the evidence there is.

**Kind:** Databases. **Keys:** The declared keys, else from the names and the rows. **Switch:** `KRUSGRAPH_DB_EXPORT`.

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/mysql](https://krusgraph.com/docs/systems/mysql).

## From the system to Fabric items

```mermaid
flowchart LR
  S["MySQL (a line-of-business or web database)"] --> P["A Copy job, or mirroring in preview"]
  P --> L["OneLake: tables in a lakehouse, or a mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **Copy job** (rule I5): full load, or incremental by a watermark column. MySQL is not in its change data capture table, and
  MariaDB has a connector of its own: [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors).
- **Dataflow Gen2 and pipelines** have the MySQL connector: [Learn](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview).
- **Mirroring is in preview**, from Azure Database for MySQL only: [Learn](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-mysql). The card therefore
  does not choose it for you.
- **The preview's limits**: version 8.0 from 8.0.21, not 8.4; no Burstable tier, high availability, read replica or gateway; a
  primary key on every table; no text or blob columns: [Learn, limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-mysql-limitations).
- **No shortcut** points at a MySQL database: [Learn, shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).

## Keys to expect

An `ID` or `id` column in each table, often an auto-increment number, and links named after the table (`post_id`) or after the
role (`post_author`). The first kind is found by its name. The second is not, and has to be said.

## What Krusgraph knows

Behind `KRUSGRAPH_DB_EXPORT`, a generic source card: the routes, their limits and the questions to ask. There is no export script
for MySQL yet, so its declared keys cannot be planned or counted before the move. After landing, `plan_backend` finds them by
its rules and `validate_plan` counts them.

##### MySQL and MariaDB without Fabric

You can check a database without Fabric, a Microsoft account or a sign-in. Behind `KRUSGRAPH_CHECK_MYSQL`,
[the check page](https://krusgraph.com/check) asks where your data is. Choose MySQL or MariaDB, run two queries yourself and paste their results.

- **The first query** reads names and types of tables and columns, the keys, and the server's own estimate of the number of rows,
  in the database you chose. No row. You get a map with each key and link, and the rule behind it or the word declared.
- **The second query** counts what you choose: repeated or empty keys, rows that point at nothing, and rows that find more than one
  row. It returns numbers only. It reads the chosen tables from end to end, so choose a quiet hour or a copy. MySQL stops it
  after five minutes; MariaDB has no such limit in the query.
- **A declared link is counted too.** InnoDB refuses a new row that points at nothing, but rows that were loaded while
  `foreign_key_checks` was 0, as when a dump is read in, were never looked at.
- **SQL to review**: keys and links that are missing and were counted and held. For what is broken you get a query that lists the
  rows, and no key. No statement deletes or changes a row.

Text against a number, or two different collations, is named and not counted: MySQL would compare them in its own way, or refuse.
The engine runs in your browser tab. What you paste is not sent anywhere and not saved, and Krusgraph never connects to the
database. [How the panel works](../CHECK-SOURCES.md).

## Traps

- **Two pages, two answers on incremental copy.** The Copy job table gives MySQL a watermark load; the MySQL connector's own page
  says full load only. Try one table before you plan on it.
- **MyISAM tables declare no links.** The storage engine has no foreign keys, so an empty list of them says nothing.
- **Key and value tables.** A table such as `wp_postmeta` has one row per property, with numbers, dates and text in one column. Turn
  it into columns before you sum anything.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. With other systems: a table that matches a known
system's names is read as that system's. With `KRUSGRAPH_OWN_MASTERS`, a database with one customer, product or supplier table by
name joins the match.

## A first step

Three tables in the shape of a website's database. Save this as `columns.csv`:

```csv columns.csv
TABLE_NAME,COLUMN_NAME,DATA_TYPE
wp_users,ID,bigint
wp_users,user_login,varchar
wp_posts,ID,bigint
wp_posts,post_author,bigint
wp_postmeta,meta_id,bigint
wp_postmeta,post_id,bigint
wp_postmeta,meta_value,longtext
```

[Install the command](https://krusgraph.com/local) and run:

```bash
krusgraph relationships --columns columns.csv --human
```

```text
source: columns list columns.csv (3 tables) (schema dbo, 3 tables)
3 tables, 2 with keys, 1 relationships
  key wp_users(ID)  [K2]
  key wp_posts(ID)  [K2]
  wp_postmeta.post_id -> wp_posts.ID  [R1]
next: krusgraph plan with the same source checks these against the rows
```

`post_id` was found and `post_author` was not: no table is called author. Say so to `plan_backend`, and give the third table its
key:

```json plan_backend
{"keys": {"wp_postmeta": ["meta_id"]},
 "confirmed": [{"source": "wp_posts", "source_cols": ["post_author"], "target": "wp_users", "target_cols": ["ID"]}]}
```

```text
3 tables, 3 with keys, 2 relationships
  key wp_users(ID)  [K2]
  key wp_posts(ID)  [K2]
  key wp_postmeta(meta_id)  [K1]
  wp_posts.post_author -> wp_users.ID  [confirmed]
  wp_postmeta.post_id -> wp_posts.ID  [R1]
```

## Sources

- Microsoft Learn, read 27 December 2026: [Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors), [the MySQL
  connector](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview), [mirroring](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-mysql), [its
  limits](https://learn.microsoft.com/en-us/fabric/mirroring/azure-database-mysql-limitations) and [shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts).
- In the repository: [data that is not in Fabric yet](../NOT-IN-FABRIC-YET.md).
- Krusgraph is independent and not affiliated with the vendor of MySQL or of MariaDB.
