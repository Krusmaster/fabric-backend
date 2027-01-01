# The check for Snowflake, Databricks, MySQL and MariaDB, without Fabric

Round CHKSRC1, 1 January 2027. Three switches, all off by default and read on every request:

| Switch | What it adds to `/check` |
| --- | --- |
| `KRUSGRAPH_CHECK_SNOWFLAKE` | Snowflake |
| `KRUSGRAPH_CHECK_DATABRICKS` | Databricks, for tables in Unity Catalog |
| `KRUSGRAPH_CHECK_MYSQL` | MySQL and MariaDB |

With any of them on, `/check` asks "Where is your data?" and shows one way in at a time. With `KRUSGRAPH_CHECK_POSTGRES` on too, the
panel for [Supabase and PostgreSQL](CHECK-POSTGRES.md) is one of the choices. No sign-in, no Microsoft account and no Fabric. Krusgraph
never connects to the database, and never asks for a password, a key or a connection string.

## The four steps

1. **Run a query.** The person copies it and runs it in the tool they already use. It reads the names and types of tables and columns
   and the keys that are declared, in the schema they chose. It reads no row. The result is one cell.
2. **Paste the result.** The page draws the map: each table's key, and each link with its rule or as declared. A link to a table in another
   schema is shown as pointing outside. When there are more than 24 tables, the map draws those with the most links and the lists hold all.
3. **Count what holds.** The person ticks keys and links and gets a second query. It returns whole numbers and part numbers only. It reads
   the chosen tables from end to end: on Snowflake and Databricks on the person's own compute, on MySQL and MariaDB on the server itself.
   One query counts at most 40 keys and links. More than that becomes several queries, numbered "2 of 3", and the answer says which
   result is missing.
4. **What holds, what is broken, and SQL to review.** Each part has its numbers. What is broken comes with a SELECT that lists at most 100
   rows, for the person's own eyes. A key or link is proposed only when it is missing, was counted and held.

## What is counted

| Part | The count | Broken when |
| --- | --- | --- |
| Key | Rows, rows with an empty key, different keys | A key is repeated, or is empty in a primary key |
| Link | Rows, rows with no key at all, rows with half a composite key, rows that point at nothing, rows that find more than one row | A row points at nothing, or finds more than one |

Each side is grouped by its key before the two are joined, so a repeated key cannot multiply a count. A row whose key is empty points at
nothing by design and is counted apart.

Some parts are named and not counted, because the number would be wrong or the query would stop: columns of different types (text against a
number), text columns with different collations, types that do not compare as a key, names with a line break, and tables that hold
another system's rows.

## What each database does with a key

| | Primary and unique keys | Foreign keys | So the page |
| --- | --- | --- | --- |
| Snowflake | Written down, not enforced, in a standard table; enforced in a hybrid table | The same | Counts a declared key too. Warns when a broken key is declared with `RELY`, because Snowflake trusts it when it plans a query |
| Databricks | Written down, never enforced. `NOT NULL` is enforced | The same | Counts a declared key too, and proposes `NOT NULL` before a primary key |
| MySQL, MariaDB | Enforced | InnoDB enforces them for rows that are written. Rows loaded while `foreign_key_checks` is 0 are not looked at afterwards | Takes a declared key as it is, and counts a declared link |

More that differs:

- **Snowflake.** Names without quotes are kept in capitals, so every name in the SQL is quoted as the catalog has it. `INFORMATION_SCHEMA`
  does not list a key's columns. The query reads them from `SHOW PRIMARY KEYS`, `SHOW UNIQUE KEYS` and `SHOW IMPORTED KEYS`, joined
  into one statement with `->>`. SHOW lists at most 10 000 rows, and the page says so when a list is that long. When the count saw fewer rows
  than the table has, a row access policy may hide some: the page then does not call the part whole.
- **Databricks.** Names have three levels and are quoted with backticks. The old `hive_metastore` has no `information_schema` and
  keeps no keys, and the page says that in plain words. A table with a row filter is named and not counted. A name with `{{` is left
  out, because the SQL editor reads that as a parameter.
- **MySQL and MariaDB.** One query for both, from MySQL 5.7.22 and MariaDB 10.5. Neither has FULL OUTER JOIN and the query does not use
  it. It keeps to `ONLY_FULL_GROUP_BY`. On MySQL the counting query asks the server to stop it after five minutes. A foreign key is
  not proposed between signed and unsigned numbers, on a partitioned table, or on a table stored with MyISAM.

## What can be pasted

The cell alone, or what the tool puts around it: CSV, TSV, Markdown, JSON, the mysql client's table, its `\G` form and its `--batch` form, a
quoted field from MySQL Workbench, and phpMyAdmin's JSON export. The export ends with a mark and says how long each list is, so a
result that was cut, by a copy or by a row limit, is refused with a sentence that says what to do. So is the result of another query, another
database's result, and counts that belong to another export.

Text that looks like a connection string, a password setting, a token or a private key is refused in the browser, is not repeated in the
answer, and the box is emptied.

## Where what is pasted is read

In the page's own Web Worker, by the Python engine that `/check` has downloaded, in the visitor's browser tab. The page's
Content-Security-Policy has `connect-src 'none'`. The pasted text is held in memory until the page is closed or reloaded. The page sends its
existing event "a check is done, on real input" when a map is shown; it carries no name and no count.

## The code

| File | What it holds |
| --- | --- |
| `fabric_backend/check_sources/common.py` | What is the same for every database, PostgreSQL too: reading a pasted result, the map, the words, the refusal of secrets |
| `fabric_backend/check_sources/flow.py` | The three answers (map, count, result) for the databases here |
| `fabric_backend/check_sources/snowflake.py`, `databricks.py`, `mysql.py` | One database each: its query, quoting, types, rules for keys, and proposed SQL |
| `fabric_backend/check_sources/page.py`, `static/sources/` | The chooser and the panel |
| `tools/check_sources_live.py` | An invented shop with planted faults, run from start to end in each database that runs locally |

Keys and links come from the same rules as the rest of Krusgraph (`infer.py`, `migrate/plan.py`, `migrate/dbcount.py`). With the switches off,
`/check`, its worker and every other page are byte for byte as before, and the panel's files are the site's 404. No MCP tool is added
or changed.

To add a database: one module with a subclass of `flow.Database`, a line in `check_sources/__init__.py`, the words in `page.py`, and a runner
in the live tool.

## Sources, read 1 January 2027

Snowflake's documentation, under `https://docs.snowflake.com/en/`:

- `sql-reference/sql/show-primary-keys`, `sql-reference/operators-flow` (the `->>` operator)
- `sql-reference/info-schema/tables`, `columns` and `table_constraints`
- `sql-reference/constraints-overview`, `constraints-create`, `constraints-alter` and `sql-reference/sql/create-table-constraint`
- `sql-reference/identifiers-syntax`, `sql-reference/collation`
- `user-guide/join-elimination` (what `RELY` does), `user-guide/ui-snowsight-query`
- The columns of `SHOW UNIQUE KEYS` and `SHOW IMPORTED KEYS`: Snowflake's package snowflake-sqlalchemy 2.1.0 on PyPI (Apache-2.0)

Databricks' documentation, under `https://docs.databricks.com/aws/en/`:

- `sql/language-manual/information-schema/tables`, `columns`, `table_constraints`, `key_column_usage`, `referential_constraints`
  and `row_filters`
- `tables/constraints`, `sql/language-manual/sql-ref-syntax-ddl-alter-table-add-constraint`
- `sql/language-manual/sql-ref-names`, `sql/language-manual/sql-ref-ansi-compliance`
- `sql/user/sql-editor/results` (what can be downloaded) and `write-queries` (parameters)

MySQL and MariaDB: the servers themselves, MySQL 8.0.46 and MariaDB 10.11.14 from Ubuntu's package archive.

Krusgraph is independent and not affiliated with Snowflake, Databricks, Oracle, MySQL or the MariaDB Foundation.
