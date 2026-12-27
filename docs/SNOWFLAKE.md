# Krusgraph on Snowflake (Draft only)

Round PLAT1 (22 December 2026) added a Snowflake adapter behind the same engine as Fabric
(`fabric_backend/platforms/snowflake.py`, the semantic view draft in `fabric_backend/snowflake_drafts.py`; the boundary is
in [ARCHITECTURE.md](ARCHITECTURE.md)). **Everything here is Draft only: unit-tested with Snowflake mocked at its SQL API,
never run against a Snowflake account.** It runs in the local stdio server only; the hosted server at krusgraph.com and
its Microsoft sign-in are unchanged and read Fabric. Krusgraph is independent and not affiliated with Snowflake.
[PLATFORMS.md](PLATFORMS.md) compares it with the other platforms.

## What it does

The same plan as on Fabric (keys K0–K5, relationships R0–R4 by names, every result with its rule), read from one
Snowflake database, and from that plan three drafts:

1. **Read.** `INFORMATION_SCHEMA.COLUMNS` of `SNOWFLAKE_DATABASE` for tables, columns and types (a `NUMBER` keeps its
   precision and scale, so `NUMBER(38,0)` reads as a whole number), and the declared PRIMARY KEY and FOREIGN KEY
   constraints. Snowflake records those constraints but does not enforce them on standard tables, so a declared key is
   K0 or R0 in the plan exactly as on a Fabric warehouse, and `validate_plan` is what says whether it holds. Snowflake's
   `INFORMATION_SCHEMA` has `TABLE_CONSTRAINTS` and `REFERENTIAL_CONSTRAINTS` but no view with a constraint's columns,
   so the columns come from `SHOW PRIMARY KEYS IN SCHEMA` and `SHOW IMPORTED KEYS IN SCHEMA`. When those are refused
   the plan comes from names, as a lakehouse's does. A foreign key whose parent is in another database or schema is left
   out (it has no target in this plan). Names are quoted exactly as Snowflake stores them, so an upper-case
   `CUSTOMERS.CUSTOMER_ID` and a quoted lower-case `"customers"."customer_id"` both work.
2. **Run SQL.** The SQL API v2: `POST /api/v2/statements` with the statement, `database`, `warehouse`, `role` and a
   120-second `timeout`; an answer `202` is polled at its `statementStatusUrl`; a statement still running after 120
   seconds is cancelled at `/api/v2/statements/{handle}/cancel`; further partitions of a result are read with
   `?partition=n`. Values arrive as strings and are typed from `resultSetMetaData.rowType` (`fixed`, `real`, `boolean`,
   `date` as days since 1970, `timestamp_*` as seconds since 1970). Snowflake stores an unquoted alias in upper case, so
   the adapter gives the engine's own aliases (`n`, `nulls`, `distinct_keys`, `orphans`) back as written. Plain HTTPS
   with `requests`; no Snowflake driver.
3. **Build, as drafts.** Views, a dbt sources file and a semantic view (below). Only `create_views` with
   `dry_run=false` writes anything, and only in a schema of its own.

## Set-up (local stdio server)

```
pip install "fabric-backend[mcp] @ git+https://github.com/Krusmaster/fabric-backend" cryptography
```

`cryptography` signs the key-pair JWT; it is not needed with an OAuth token. Then add the server to your MCP client with
these environment variables:

| Variable | Value |
| --- | --- |
| `KRUSGRAPH_PLATFORM` | `snowflake` |
| `SNOWFLAKE_ACCOUNT` | the account identifier, for example `myorg-myaccount` |
| `SNOWFLAKE_HOST` | the account URL, only when it is not `https://<account>.snowflakecomputing.com` |
| `SNOWFLAKE_DATABASE` | the database to read |
| `SNOWFLAKE_WAREHOUSE` | the warehouse that runs the queries |
| `SNOWFLAKE_ROLE` | the role, when not the user's default |
| `SNOWFLAKE_USER` | the user, for key-pair sign-in |
| `SNOWFLAKE_PRIVATE_KEY_PATH` | the PKCS#8 PEM file of the user's key pair on this machine, for key-pair sign-in |
| `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE` | the key's passphrase, when it is encrypted |
| `SNOWFLAKE_OAUTH_TOKEN` | an OAuth access token, instead of the key pair |

Sign-in is one of two:

- **Key pair (JWT).** The user's public key is set on the Snowflake user (`ALTER USER ... SET RSA_PUBLIC_KEY`, done by
  you or an administrator). Krusgraph signs a JWT with the private key (RS256; `iss` is
  `ACCOUNT.USER.SHA256:<fingerprint of the public key>`, `sub` is `ACCOUNT.USER`, valid for under an hour and renewed
  before it runs out) and sends it with `X-Snowflake-Authorization-Token-Type: KEYPAIR_JWT`.
- **OAuth.** An access token from the account's OAuth integration, sent with
  `X-Snowflake-Authorization-Token-Type: OAUTH`. Krusgraph does not refresh it.

`SNOWFLAKE_OAUTH_TOKEN` and `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE` may instead be kept in the operating system's keychain
(the `keyring` package, service `krusgraph`, the variable's name as the user name). Never put a key, a passphrase or a
token in a repository. Tools take the schema without the database (`schema="shop"`).

## Every local tool on Snowflake

| Tool | Status | On Snowflake |
| --- | --- | --- |
| `list_tables` | Draft only | `INFORMATION_SCHEMA.COLUMNS` of `SNOWFLAKE_DATABASE` |
| `plan_backend` | Draft only | inference on names; declared (not enforced) PRIMARY KEY / FOREIGN KEY constraints are K0 / R0 |
| `validate_plan` | Draft only | the counting queries in Snowflake SQL on `SNOWFLAKE_WAREHOUSE` |
| `review_plan` | Draft only | the review file over the Snowflake plan; with `validate=true` the counts from the warehouse |
| `sample_rows` | Draft only | `LIMIT n`; columns that look like personal data by name are masked |
| `join_path` | Draft only | the chain in Snowflake SQL (three-part names, `LIMIT`) |
| `data_dictionary` | Draft only | as on Fabric, from the Snowflake schema |
| `dbt_schema` | Draft only | `database` is the Snowflake database, as dbt-snowflake reads a source |
| `analyze_schema` | Draft only | as on Fabric |
| `suggest_relationships` | Draft only | inclusion counts in Snowflake SQL |
| `create_views` | Draft only | `CREATE OR REPLACE VIEW ... COMMENT = '...'` in a schema of its own (`CREATE SCHEMA IF NOT EXISTS`); dry run by default; never drops |
| `snowflake_semantic_view_draft` | Draft only | the plan as one semantic view in YAML, with `verify_sql` (checks it, creates nothing) and `create_sql`; runs neither. `validate=true` counts first and writes only the relationships whose count held; without it each relationship is marked "not counted" |
| `create_backend` | Not on Snowflake | an API for GraphQL is a Fabric item; mirror the database into Fabric and use the hosted server |
| `rayfin_connector`, `ontology_draft` | Not on Snowflake | they read Fabric items |
| `semantic_model_draft` | Not on Snowflake | Direct Lake reads a Fabric SQL analytics endpoint; `snowflake_semantic_view_draft` is Snowflake's own semantic layer |
| `silver_notebook_draft`, `analysis_notebook_draft` | Not on Snowflake | Fabric notebooks for a lakehouse |
| `analysis_plan` | Not on Snowflake | its counting statements are written for the Fabric SQL analytics endpoint and SQL Server |
| `answer_query_draft` | Planned | the drafted query is T-SQL; `join_path` gives the joins in Snowflake SQL |
| `plan_migration` | Not on Snowflake | with `fabric_schema` only; without it the tool reads only exported metadata files ([MIGRATE-DATABRICKS-SNOWFLAKE.md](MIGRATE-DATABRICKS-SNOWFLAKE.md)) |

A tool marked Not on Snowflake answers `kind: unsupported` with the hint above, before any query. The `databricks_*`
tools answer `unsupported` on Snowflake, and `snowflake_semantic_view_draft` answers `unsupported` elsewhere. The
decision file (`record_decision`, `list_decisions`) keeps Snowflake decisions under their own scope.

## The drafts and what they rest on

Nothing has run on Snowflake. The syntax rests on these pages of Snowflake's documentation, read on 22 December 2026
(the pages were opened, not read through summaries):

| Page | URL | What it settles |
| --- | --- | --- |
| COLUMNS view | https://docs.snowflake.com/en/sql-reference/info-schema/columns | the columns read: `TABLE_SCHEMA`, `TABLE_NAME`, `COLUMN_NAME`, `ORDINAL_POSITION`, `IS_NULLABLE`, `DATA_TYPE`, `NUMERIC_PRECISION`, `NUMERIC_SCALE` |
| Snowflake Information Schema | https://docs.snowflake.com/en/sql-reference/info-schema | `TABLE_CONSTRAINTS` and `REFERENTIAL_CONSTRAINTS` exist; there is no `KEY_COLUMN_USAGE` |
| SHOW PRIMARY KEYS | https://docs.snowflake.com/en/sql-reference/sql/show-primary-keys | `IN SCHEMA`; output `created_on`, `database_name`, `schema_name`, `table_name`, `column_name`, `key_sequence`, `comment`, `constraint_name`, one row per key column, lower-case names; not enforced on standard tables |
| Identifier requirements | https://docs.snowflake.com/en/sql-reference/identifiers-syntax | unquoted names are stored and resolved in upper case; a double quote inside a quoted name is doubled |
| CREATE VIEW | https://docs.snowflake.com/en/sql-reference/sql/create-view | `CREATE OR REPLACE VIEW <name> ... COMMENT = '<string_literal>' AS <select>` |
| Submitting a request to execute SQL statements | https://docs.snowflake.com/en/developer-guide/sql-api/submitting-requests | the body: `statement`, `timeout`, `database`, `schema`, `warehouse`, `role` |
| Authenticating to the server | https://docs.snowflake.com/en/developer-guide/sql-api/authenticating | `iss` = `ACCOUNT.USER.SHA256:<fingerprint>`, `sub` = `ACCOUNT.USER`, both upper case; a locator without its region; periods in the account identifier become hyphens; valid for at most one hour; `X-Snowflake-Authorization-Token-Type` is `KEYPAIR_JWT` or `OAUTH` (optional) |
| Key-pair authentication and key-pair rotation | https://docs.snowflake.com/en/user-guide/key-pair-auth | the PKCS#8 key file; the fingerprint is the SHA-256 of the public key in DER form, base64 |
| Handling responses | https://docs.snowflake.com/en/developer-guide/sql-api/handling-responses | 202 or 429 with a statement handle means still running, 422 an error; every value is a string; `DATE` is days since the epoch; `TIME`, `TIMESTAMP_LTZ` and `TIMESTAMP_NTZ` are seconds since the epoch with 9 decimals; `TIMESTAMP_TZ` adds a space and the offset in minutes plus 1440; further partitions with `?partition=n`, gzip-compressed, without metadata |
| Snowflake SQL API reference | https://docs.snowflake.com/en/developer-guide/sql-api/reference | the `ResultSet` (`resultSetMetaData.rowType`, `partitionInfo`, `data`, `statementHandle`, `statementStatusUrl`) and `POST /api/v2/statements/{handle}/cancel` |
| YAML specification for semantic views | https://docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec | the keys below; no `join_type` or `relationship_type` (inferred from the keys) |
| SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML | https://docs.snowflake.com/en/sql-reference/stored-procedures/system_create_semantic_view_from_yaml | `CALL` with `'<database>.<schema>'`, the YAML as a dollar-quoted string, `verify_only` (TRUE checks and creates nothing); CREATE SEMANTIC VIEW on the schema and SELECT on the tables; OWNERSHIP to replace one |

- **Views:** `CREATE OR REPLACE VIEW "DB"."krusgraph"."vw_orders" COMMENT = '...' AS SELECT ...`, the same wide views as
  on Fabric with the reason as the comment. Rights: USAGE on the database, CREATE SCHEMA when the views' schema is new,
  CREATE VIEW on it.
- **dbt** (`dbt_schema`): the sources file with `database:` set to the Snowflake database; the tests are dbt's own
  (`unique`, `not_null`, `relationships`) and the same as on Fabric.
- **Semantic view:** one YAML with `name`, `description`, `tables` (each with `base_table` {database, schema, table},
  `primary_key` {columns}, `dimensions`, `time_dimensions`, `facts` with `data_type` and `metrics` with an aggregate
  over the table's facts, such as `SUM(order_items.quantity)`) and `relationships` (`left_table` holds the foreign key,
  `right_table` is referenced, `relationship_columns` with `left_column` and `right_column`). Facts and metrics are the
  sums `semantic_model_draft` would suggest and a row count per fact table. A relationship is a candidate only where
  the right table has a key in the plan and the relationship points at exactly that key; the others are listed in
  `relationships_left_out`. Which candidates are written depends on the counts (next section). Personal columns are
  left out unless `show_personal_data=true`. `verify_sql` is
  `CALL SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML('<database>.<schema>', $$<yaml>$$, TRUE)`, which checks the YAML and
  creates nothing; `create_sql` ends with `FALSE` and creates the view. Krusgraph runs neither.

## Relationships in the semantic view: only what was counted (SNOWDRIFT1, 26 December 2026)

Snowflake's page says "Relationships define how logical tables join together", and that the relationship type "is
automatically inferred from the data and primary key definitions"
(https://docs.snowflake.com/en/user-guide/views-semantic/semantic-view-yaml-spec, read again on 26 December 2026; the
page shows no date). A relationship in the YAML is therefore a join every query over the semantic view can take. The
plan's relationships come from names (R1–R4) or from a declared FOREIGN KEY (R0), and Snowflake does not enforce a
declared one on a standard table ("Snowflake doesn't enforce PRIMARY KEY, UNIQUE, and FOREIGN KEY constraints on
standard tables", https://docs.snowflake.com/en/sql-reference/constraints-overview; hybrid tables enforce them), so
neither says anything about the rows. Until this round the draft wrote all of them.

`snowflake_semantic_view_draft` now takes `validate` and `max_items`, the same two arguments as
`databricks_constraints_draft`, and `snowflake_drafts.semantic_view` takes `validation` (the answer of
`validate_plan`), the same parameter as `databricks_drafts.constraints`.

- **`validate=true`.** The counting queries of `validate_plan` run first (read-only, on `SNOWFLAKE_WAREHOUSE`). A
  relationship goes under `relationships:` only when its count held: at least one row has a value, every row with a
  value found its row in the right table, and the key it points at was counted unique in the same run (rows, no NULL,
  as many distinct values as rows). A declared foreign key (R0) needs the same count. Each written relationship carries
  its rule and the count in a comment, for example `# counted: holds for all 60 rows with a value`.
- **Left out.** A relationship that was counted and failed, or was not counted (beyond `max_items`, the time budget, a
  query that failed), is not written. It is listed in a comment block at the end of the YAML, one line each:
  `#   orders.customer_id -> customers.customer_id | R1 | 35 of 60 | 25 of 60 rows with a value find no row in customers`.
  The fields are the relationship, the rule, the count (rows with a value that found their row, or `not counted`) and
  the reason. The same list is `relationships_held_back` in the answer.
- **Without `validate`** (the default, as before). Every candidate is still written, so a caller that reads
  `relationships:` gets the same entries as before. Each one now has the comment `# not counted`, a three-line
  `# NOT COUNTED` comment stands above `relationships:`, and the answer's `note` starts with "Relationships: not
  counted". The answer also has `validated` (false), `counts` (the same sentence) and `relationships_not_counted`.

What changed in the output without `validate`: only YAML comments and the new answer fields; the parsed YAML is the
same document as before. The YAML keys were compared with the specification page on 26 December 2026 and needed no
change (`name`, `left_table`, `right_table`, `relationship_columns` with `left_column` and `right_column`; still no
`join_type` or `relationship_type`). The page also has `unique_keys`, ASOF and range relationships; the draft writes
none of them. Not run against an account: whether `SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML` keeps or drops the comments
is not stated on the page, and the counts are tested on the mocked SQL API only.

## Uncertainties

- Not run against an account: every request and answer shape is mocked in `tests/snowflake_support.py`, following the
  pages above.
- `SHOW IMPORTED KEYS` has no page in Snowflake's SQL reference (the address answers 404). It is the command Snowflake's
  JDBC driver runs for `getImportedKeys`; its output names (`pk_database_name`, `pk_schema_name`, `pk_table_name`,
  `pk_column_name`, `fk_schema_name`, `fk_table_name`, `fk_column_name`, `key_sequence`, `fk_name`) are not confirmed
  by a reference page. When it fails, the declared primary keys are still read and the links come from names.
- The account identifier: the authentication page's table says periods become hyphens, while its Python sample cuts the
  identifier at the first period (and, without one, at a hyphen). Krusgraph keeps a locator without its region
  (`xy12345.us-east-2.aws` → `XY12345`) and otherwise turns periods into hyphens; it never cuts at a hyphen, which would
  break an organisation-account name.
- The semantic view YAML: how it resolves a lower-case, quoted column name (`"customer_id"`) is not stated on the page.
  Run `verify_sql` first.

## A hosted Snowflake sign-in (not built)

The hosted server signs users in with Microsoft Entra and reads Fabric. A hosted Snowflake path would need the
customer's Snowflake account to trust Krusgraph through an OAuth security integration, each call running with the
user's own role. Nothing of this exists in code. Today a Snowflake database mirrored into Fabric is read on the Fabric
side by the hosted server.
