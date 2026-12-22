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
pip install "fabric-backend[mcp]" cryptography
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
| `snowflake_semantic_view_draft` | Draft only | the plan as one semantic view in YAML, with `verify_sql` (checks it, creates nothing) and `create_sql`; runs neither |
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

docs.snowflake.com could not be opened from the environment this was written in. The syntax below follows Snowflake's
documentation as known before this round, confirmed only through search summaries; nothing has run on Snowflake.

- **Views** (`sql/create-view`): `CREATE OR REPLACE VIEW "DB"."krusgraph"."vw_orders" COMMENT = '...' AS SELECT ...`,
  the same wide views as on Fabric with the reason as the comment. Rights: USAGE on the database, CREATE SCHEMA when the
  views' schema is new, CREATE VIEW on it.
- **dbt** (`dbt_schema`): the sources file with `database:` set to the Snowflake database; the tests are dbt's own
  (`unique`, `not_null`, `relationships`) and the same as on Fabric.
- **Semantic view** (`user-guide/views-semantic/semantic-view-yaml-spec`,
  `sql-reference/stored-procedures/system_create_semantic_view_from_yaml`): one YAML with `name`, `description`,
  `tables` (each with `base_table` {database, schema, table}, `primary_key` {columns}, `dimensions`,
  `time_dimensions`, `facts` and `metrics`, each with `name` and `expr`) and `relationships` (`left_table`,
  `right_table`, `relationship_columns` with `left_column` and `right_column`). Facts and metrics are the sums
  `semantic_model_draft` would suggest and a row count per fact table. A relationship is written only where the right
  table has a key in the plan and the relationship points at exactly that key; the others are listed in
  `relationships_left_out`. Personal columns are left out unless `show_personal_data=true`. `verify_sql` is
  `CALL SYSTEM$CREATE_SEMANTIC_VIEW_FROM_YAML('<database>.<schema>', $$<yaml>$$, TRUE)`, which checks the YAML and
  creates nothing; `create_sql` ends with `FALSE` and creates the view. Krusgraph runs neither.

## Uncertainties

- Not run against an account: every request and answer shape is mocked in `tests/snowflake_support.py`.
- The output column names of `SHOW PRIMARY KEYS` (`schema_name`, `table_name`, `column_name`, `key_sequence`,
  `constraint_name`) and `SHOW IMPORTED KEYS` (`pk_*` and `fk_*` names, `key_sequence`, `fk_name`) are from memory, not
  confirmed against the reference pages this round.
- The JWT claims (account part upper case; a locator given with its region is the locator alone) and the token-type
  header values `KEYPAIR_JWT` and `OAUTH` are from the SQL API's authentication page as known before; Snowflake's own
  Java sample sends `KEYPAIR_JWT`.
- The encoding of `date` and `timestamp_*` values in the SQL API's JSON (days and seconds since 1970) is from the
  handling-responses page as known before, not confirmed.
- The semantic view YAML keys are not confirmed in detail, and whether a fact needs `data_type`; run `verify_sql` first.
- Large results: partitions are read one by one; a result in Snowflake's compressed (gzip) partitions is not handled.

## A hosted Snowflake sign-in (not built)

The hosted server signs users in with Microsoft Entra and reads Fabric. A hosted Snowflake path would need the
customer's Snowflake account to trust Krusgraph through an OAuth security integration, each call running with the
user's own role. Nothing of this exists in code. Today a Snowflake database mirrored into Fabric is read on the Fabric
side by the hosted server.
