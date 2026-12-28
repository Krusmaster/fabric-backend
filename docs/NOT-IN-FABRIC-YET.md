# My data is not in Fabric yet

Written 27 December 2026 by round DBPATH1. The parts before landing are behind the operator switch `KRUSGRAPH_DB_EXPORT`
(off by default), and the hosted tool also needs `KRUSGRAPH_MIGRATION_TOOLS`. Not yet tried live: no customer database, and
nothing landed in Fabric ([LIVE-TEST.md](LIVE-TEST.md)).

Krusgraph reads tables that are in Microsoft Fabric. If yours are still in a database somewhere else, this is the way there,
in five steps. Krusgraph never connects to your database and never moves a row: people you trust run what is run, and you see
every file before it is sent.

```mermaid
flowchart LR
  A["1. Export: a list of tables, no rows"] --> B["2. Plan: keys, links, how each table can land"]
  B --> C["3. Count: does it hold? (optional)"]
  C --> D["4. Land: Fabric copies the tables"]
  D --> E["5. Build: check again, then create"]
```

| Step | Who does it | What you get |
|---|---|---|
| 1. Export | your database administrator | one file with the names of tables and columns, and which keys the database knows. No rows |
| 2. Plan | you, with Krusgraph | which columns identify a row, how the tables connect, and how each table can get into Fabric |
| 3. Count (optional) | your database administrator | for each key and link: it holds, it is broken (by how many rows), or it was not counted |
| 4. Land | whoever runs Fabric, with the database administrator | the tables in Fabric, kept up to date or copied once |
| 5. Build | you, with Krusgraph | the plan counted on the landed rows, and then the report, the API or the ontology you say yes to |

## The steps in plain words

**1. Export.** The database keeps a list of its own tables. A short script reads that list and nothing else. It is there for SQL
Server and PostgreSQL. For Oracle, MySQL and Db2 there is no script yet: go to step 4 with the tables you need, and
Krusgraph works out the rest once they have landed.

**2. Plan.** Krusgraph reads the file and says, for example: "each order has a customer number, and it points at the
customer table". Every such line says where it comes from: the database itself, or one of Krusgraph's rules. It also says how
each table can land. *Mirroring* keeps a copy in Fabric up to date by itself. A *Copy job* copies the table when you tell it to
or on a schedule. Not every table can be mirrored, and the plan says why.

**3. Count.** A database can say that every order has a customer without it being true of old rows. A second script counts it.
The answer is numbers only, for example "7 of 500 orders point at a customer that is not there". You can fix that before the
move, or move it as it is and know. The script reads the tables, so the database administrator decides when, and which
tables. Numbers the database only estimates are shown as estimates.

**4. Land.** A person sets up the mirroring or the Copy job in Fabric. Krusgraph does not do this. What each kind of database
needs is on its page: [SQL Server](systems/SQL-SERVER.md), [PostgreSQL](systems/POSTGRESQL.md), [Oracle](systems/ORACLE.md),
[MySQL](systems/MYSQL.md), [Db2](systems/DB2.md).

**5. Build.** In Fabric, `plan_backend` and `validate_plan` make the plan again on the real tables and count it there. Rows may
have changed on the way. Then you choose what to build. Each thing is shown first as a dry run and is created only when you
say yes.

## Where to begin

On a server where the operator has set `KRUSGRAPH_OUTSIDE_FABRIC` (off by default, round DBSTART1), the start tool and
`/app` offer the choice "My data is not in Fabric yet". It asks which database it is, and then shows the ways that work there:

- **Export a list of the tables.** The suggested way for SQL Server and PostgreSQL. You get a note to send to the
  database administrator, with the script. On `/app` you choose the file they give back; your browser reads it first, and it is
  sent only when you press Send. Krusgraph makes the plan in memory and does not keep the file.
- **Do it on your own computer.** The same script and the same plan with the command line or the local server. The file is
  not sent to Krusgraph's server.
- **Land the tables first.** For Oracle, MySQL and Db2 this is the one way today. You see what each route needs and who does it.

A database that is not listed, files such as CSV or Excel, Databricks and Snowflake each have their own answer with links.
When the tables are in Fabric, the usual path goes on. For SQL Server and PostgreSQL it can also set the landed tables next to
your plan: which tables arrived, and whether each key and link holds. Equal numbers do not mean that every value is equal.

## An example

The invented company Alpha AB has a PostgreSQL database with ten tables ([the schema](../tests/fixtures/dbpath1/count16.sql)).

1. The export lists ten tables. The database declares nine keys and seven links; Krusgraph's rules find one more of each.
2. The plan says that eight tables can be mirrored (one of them at a cost, since it has no key the database knows) if the database runs on Azure Database for PostgreSQL flexible server, and
   that two take a Copy job: one has a space in its name, and one has a key that allows empty values.
3. The count says that 11 keys and links hold, 4 are broken and 3 were not counted, because the role that ran it may not read
   every row of two tables. One of the broken: 7 of 500 orders point at a customer that is not there.
4. Alpha AB corrects the seven orders, lands the tables, and goes on in Fabric.

Steps 1 to 3 were run on a local test server. Step 4 was not.

## For the database administrator

You are asked to approve two scripts. Both are plain SQL text: read them before you run them, and read the result before you
send it. The details are in [DB-EXPORT.md](DB-EXPORT.md).

| | The export script | The counting script |
|---|---|---|
| Reads | catalog views and the engine's own row estimates | **the tables themselves**, each part from end to end |
| Writes | nothing | nothing. SQL Server may add statistics of its own on the counted columns, as for any query |
| Right it needs | SQL Server: VIEW DEFINITION. PostgreSQL: to connect | SELECT on the tables you let it count; on SQL Server also VIEW DEFINITION |
| Gives back | names, types, keys, estimates | a part number and whole numbers; no names, no values |
| Load | small | one full read per table, and a join per link; see below |
| Can be run in part | one schema at a time | yes: delete any part, or run one at a time |
| Run by Krusgraph on | SQL Server 2022, PostgreSQL 16 | SQL Server 2022, PostgreSQL 16 |

**Before you run the counting script**

- Choose a quiet hour, or a readable copy with the same database name.
- Look at the size in the comment above each part. Parts over ten million estimated rows are in files of their own: run those
  only if you want to.
- Each part has a limit of its own: five seconds of waiting for a lock and five minutes in all. On SQL Server the five minutes
  are sqlcmd's `-t 300`; Management Studio does not stop a long query.
- On SQL Server without row versioning (READ_COMMITTED_SNAPSHOT off), the script locks one page at a time while it reads, so a
  writer can wait for a moment, and a part gives up when another transaction holds a row for more than five seconds.
- An ALTER TABLE waits until the part that reads the table is done, and everyone after it waits too: do not change tables meanwhile.
- On PostgreSQL a long part holds back VACUUM's clean-up while it runs.
- Use a role that sees every row. Row-level security makes PostgreSQL's part fail; on SQL Server it hides rows
  without an error, and the plan then says that the table is not counted.

**What landing will ask of you.** These change the source or its server, so they are your decision, whatever a plan says:

| Database | Mirroring needs | A Copy job needs |
|---|---|---|
| SQL Server 2016 to 2022 | change data capture, set up by a sysadmin; a primary key per table | a login that may read |
| SQL Server 2025 | Azure Arc | a login that may read |
| Azure SQL Database | ALTER ANY EXTERNAL MIRROR for the login; change data capture off | a login that may read |
| Azure SQL Managed Instance | depends on the update policy | a login that may read |
| Azure Database for PostgreSQL | logical write-ahead log and an extension, with a restart; a role that owns the tables | a role that may read |
| PostgreSQL elsewhere | not taken | a role that may read |
| Oracle | ARCHIVELOG mode (a restart when it is off), supplemental logging, a data gateway | a user that may read |
| MySQL | in preview, Azure Database for MySQL 8.0 only | a user that may read |
| Db2 | not taken | a user that may read, and a data gateway |

A database behind a firewall needs a data gateway for either way. The pages behind this table, with their dates, are in
[DB-EXPORT.md section 8](DB-EXPORT.md#8-the-pages-read) and on each system's page. If the database belongs to a business
system, ask its vendor before you switch anything on.
