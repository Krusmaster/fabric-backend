# The check for Supabase and PostgreSQL, without Fabric

Round SUPA1, 29 December 2026. Behind `KRUSGRAPH_CHECK_POSTGRES` (off by default, read on every request). While it is on,
`/check` has a panel, "Supabase or PostgreSQL?". `/check#postgres` opens it. No sign-in, no Microsoft account and no Fabric.

## The four steps

1. **A query to copy.** The PostgreSQL export of [DB-EXPORT.md](DB-EXPORT.md) as one SELECT for the schema `public`: names and types of
   tables and columns, declared keys, and PostgreSQL's row estimates, in one JSON cell. An SQL editor shows the last
   statement's result only, so the export's read-only transaction is left out; a SELECT changes nothing without it.
2. **The map.** Keys and links with their rule, or declared. A foreign key into another schema, such as `auth.users`, is shown as
   pointing outside. When there are more than 24 tables, the map draws those with the most links and the lists hold all.
3. **A counting query**, written for the parts the person ticks. What the database enforces itself, and tables with an
   estimate of a million rows or more, are not ticked beforehand. One query counts at most 100 parts; results can be pasted one under another. It returns whole numbers and part numbers in one cell.
4. **What holds, what is broken, and SQL to review.** A key is proposed only when it is missing, was counted and held.

## Where what is pasted is read

In the page's own Web Worker, by the Python engine that `/check` has downloaded, in the visitor's browser tab. The page's
Content-Security-Policy has `connect-src 'none'`, and the worker may load the engine's files only. The pasted text is held in memory
until the page is closed or reloaded. The page sends its existing event "a check is done, on real input" when a map is shown;
it carries no name and no count.

Text that looks like a connection string, a password setting, a Supabase key, a token or a private key is refused in
the browser, is not repeated in the answer, and the box is emptied. A column that is called `password` is only a name.

## The SQL it proposes

- Primary keys first, then foreign keys as `NOT VALID`, then `VALIDATE CONSTRAINT` as a step of its own. PostgreSQL's documentation
  describes that order as the one with the least effect on other work. Up to version 17 a partitioned table does not take
  `NOT VALID` on a foreign key, so there the key is checked at once.
- Not proposed, with the reason: a partitioned table's primary key, tables that inherit, views and foreign tables, columns of
  different types, and a target without a key that was counted and held or that the database enforces.
- For what is broken: a SELECT that lists at most 100 rows. No statement deletes, updates or inserts.
- Every name is quoted. A constraint name is kept within 63 bytes and does not repeat one that the export lists.

## Counting under row-level security

A role that row-level security applies to sees fewer rows, and a count would then be wrong without saying so. The counting query
asks PostgreSQL (`row_security_active`) for each part and names the parts it applies to. Those are shown as not counted.

## What is reused

| Part | From |
| --- | --- |
| The export, its reader, its size limit | `migrate/dbexport.py` |
| Keys and links with their rules | `migrate/plan.py`, `infer.py` |
| The counts, their words and their binding to one export | `migrate/dbcount.py` |
| The engine in the browser, the worker, the map | `browser_check.py`'s engine archive, `static/check-worker.js`, `static/map.js` |

New: `check_postgres.py` and `static/postgres/`. With the switch off, `/check`, its worker and every other page are byte for
byte as before, and the panel's files are the site's 404. No MCP tool is added or changed.

## Sources, read 29 December 2026

- PostgreSQL's documentation, `doc/src/sgml/ref/alter_table.sgml` in its source repository, versions 17 and 18: `NOT VALID`,
  `VALIDATE CONSTRAINT`, their locks and the partitioned tables.
- Supabase's documentation in its source repository: tables and `public`, `auth.users` and foreign keys to it, dashboard timeouts,
  API key formats; and its dashboard's source code for the Export menu (JSON, CSV, Markdown).

Krusgraph is independent and not affiliated with Supabase, Lovable or the PostgreSQL project.
