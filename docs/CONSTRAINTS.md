# Keys for the data agent: a constraints draft (FK1)

24 December 2026, round FK1. Behind the operator switch `KRUSGRAPH_FK1`, off by default; off, every answer is as before.

Microsoft's Fabric roadmap ([aka.ms/fabricrm](https://aka.ms/fabricrm)) lists "Relationship Context for SQL Sources"
for Fabric data agents, a preview planned for the first quarter of 2027: the agent is to follow the foreign keys declared
between SQL tables. Fabric declares such keys only as `NOT ENFORCED`. Krusgraph already counts each key and relationship
of the plan against the rows; this draft turns the ones the counts support into T-SQL you can run yourself.

**Krusgraph runs none of these statements.** The draft is text in the answer; nothing in Fabric changes until you run it.

## Where it shows

`create_data_agent` with `validate=true`, in the dry run (and in the answer after Create), under `keys_for_agent`:

- `statements`: one per key and relationship, primary keys first, then foreign keys. Each has the rule, the counts and a
  comment line such as `-- K5 order_items(order_id, line_no): unique in all 134 rows (134 rows, 0 NULLs, 134 distinct,
  counted 2026-12-24T10:00:00Z)`.
- `script`: all statements in order, ready to paste into the SQL editor.
- `left_out`: every key and relationship that is not drafted, with the reason.
- `counted_at`: when the counts were taken (UTC). `note`: what Learn says for this kind of source. `sources`: the Learn pages.

Without `validate=true` nothing was counted, so `statements` is empty and the note says to count first. No new tool and
no new parameter: the hosted listing is unchanged.

## What is drafted, and what is left out

Strict, by the counts only:

| Drafted | Left out |
|---|---|
| A key counted unique: rows above 0, no NULL, as many distinct values as rows | Duplicates, NULLs, an empty table, a key not counted |
| A relationship with rows with a value and 0 orphans, whose target key is drafted and whose columns are that key | Any orphans (also those that match only after trimming or stripping zeros), no rows with a value, a target key that is not unique or not drafted, columns that are not the target's key, time-valid or conditional links, a relationship not counted |

Names are deterministic: `PK_<table>_<hash>` and `FK_<source>_<columns>_<target>_<hash>`, characters outside letters,
digits and underscores made underscores, the readable part cut to 100 characters and 8 characters of a hash of the exact
names after it, so a name stays within T-SQL's 128 characters and two keys never share one. Identifiers are quoted with
the same bracket quoting as the counting queries; the statement runs through `EXEC(N'...')` with single quotes doubled.

Each statement is guarded, so running the script twice changes nothing:

```sql
IF NOT EXISTS (SELECT 1 FROM sys.key_constraints WHERE name = N'PK_orders_01d5cfa8' AND parent_object_id = OBJECT_ID(N'[shop].[orders]'))
    EXEC(N'ALTER TABLE [shop].[orders] ADD CONSTRAINT [PK_orders_01d5cfa8] PRIMARY KEY NONCLUSTERED ([order_id]) NOT ENFORCED');
```

Foreign keys use `sys.foreign_keys` in the same way.

## What Learn says (read 24 December 2026)

- [Primary keys, foreign keys, and unique keys](https://learn.microsoft.com/fabric/data-warehouse/table-constraints)
  (applies to the SQL analytics endpoint and Warehouse): `PRIMARY KEY` only with `NONCLUSTERED` and `NOT ENFORCED`,
  `FOREIGN KEY` only with `NOT ENFORCED`, `UNIQUE` only with `NONCLUSTERED` and `NOT ENFORCED`; added with `ALTER TABLE`,
  not inline in `CREATE TABLE`; limitations with Git integration.
- [T-SQL surface area](https://learn.microsoft.com/fabric/data-warehouse/tsql-surface-area): the constraints are listed
  under the `ALTER TABLE` operations of the Warehouse, and creating and altering tables is "only supported in Warehouse
  ..., not in the SQL analytics endpoint of the Lakehouse".
- [ALTER TABLE for Fabric](https://learn.microsoft.com/sql/t-sql/statements/alter-table-transact-sql?view=fabric):
  applies to Warehouse and SQL database in Fabric; the SQL analytics endpoint is not named.
- [SQL analytics endpoint](https://learn.microsoft.com/fabric/data-engineering/lakehouse-sql-analytics-endpoint),
  Limitations: after a foreign key is added between tables in the SQL analytics endpoint, no further schema changes reach
  those tables (new Delta columns, for example).

**Where the sources disagree.** The constraints page and the endpoint page say keys can be added on the SQL analytics
endpoint; the surface-area page and the `ALTER TABLE` reference name only the Warehouse. So for a lakehouse or a mirrored
database the note says so, with the endpoint page's warning: try one statement first, and if the endpoint refuses it,
declare the same keys in a warehouse. For a SQL database no statements are drafted: it declares enforced keys in its own
schema, and `NOT ENFORCED` is the syntax of the Warehouse and the endpoint.

Learn does not say whether a nullable key column is refused for `PRIMARY KEY ... NOT ENFORCED`; its example uses a
`NOT NULL` column. Lakehouse tables usually have nullable columns. Not tried in Fabric (docs/LIVE-TEST.md).

## The editor

Not in the item editor in this round: the data agent step would need its own download and words. A later round.
