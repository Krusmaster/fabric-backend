# Tracing a column back to its source

Round COLLIN1, 29 December 2026. Behind `KRUSGRAPH_COLUMN_LINEAGE` (off by default, read on every request). While it is on, the page
`/trace` answers, and `/check` has a link to it. No sign-in, no Microsoft account and no Fabric. How a person uses it is on the
docs page "Trace a column back to its source"; this page is for those who change it.

## Where things are

| Part | File |
| --- | --- |
| The page, its policy, its example, the archive the worker loads | `fabric_backend/column_trace/page.py` |
| Files into SQL statements and notebook cells; passwords and keys; the columns a person pastes | `read.py` |
| SQL statements into columns with their sources | `engine.py` |
| PySpark chains into the same columns | `frames.py` |
| The answer for the page, hidden values, the text version | `answer.py` |
| The Excel file, with the standard library | `xlsx.py` |
| The browser's side and the vendored parser | `fabric_backend/static/trace/` |

A page of its own and not a panel on `/check`: the input is code and not tables, the answer is a mapping and not a plan, and the parser is
loaded only by those who need it. `/trace` is not in the menu or the sitemap.

## Never guessed

sqlglot parses, and only that. Which column a name means is decided in `engine.py`, and only when the SQL settles it:

- A column without its table is settled when one table is in scope, or when the columns of every table in scope are known and one has it.
- `SELECT *` is settled when the columns are known: from a `CREATE TABLE`, from an earlier step, or pasted by the person. A later step
  that asks for a column by name is still followed through the star.
- A name with fewer parts (`orders`) is not joined with one that has more (`dbo.orders`). The page asks, and the person answers.
- A file, a procedure and a notebook each have an order inside. Between files there is none, so every write to a table counts.
- What the parser does not take, or the rules do not know, is in "Not read" with its line, and the columns that depend on it are "not certain".

sqlglot has a lineage function of its own. It is not used: on some statements, `CROSS APPLY` among them, it names a source that is not
the right one and says nothing about it. `test_the_parsers_own_lineage_is_not_used_and_why` keeps an example.

## What leaves the browser

Nothing that was opened or pasted. The page's Content-Security-Policy has `connect-src 'none'`; its worker may connect to the path of
its Python runtime, the parser's wheel and the engine's archive, on the page's own host. The page sends no event and stores
nothing. `tests/collin1_trace_browser.js` lists every request that the page and its worker make.

Code is never run: SQL is parsed, and a notebook's Python is read with `ast`.

A file with something that looks like a password, a key, a token or a connection string is refused whole, before anything else reads it. The
answer has the kind and the line, never the value. The other files are still read.

Written-out values stay in the expressions, because `'A' -> 'Active'` is part of what a person must rebuild. Values that look
like an e-mail address, a phone number, a personal identity number or an account number are `(hidden)` always. One choice hides every
text and number.

## The download

An `.xlsx` and not a CSV. Excel reads a CSV by the computer's regional settings: with Swedish settings the separator is a semicolon and the
decimal sign a comma, so one CSV cannot suit both, and a cell that begins with `=`, `+`, `-` or `@` becomes a formula. In the `.xlsx`
every name and expression is written as text (`inlineStr`; only levels, orders and lines are numbers), and those cells are also marked as quoted (`quotePrefix`), so they stay text when a person edits them.

Sheets: Mapping (one row for each source of each step), First sources (one row for each column, with every kind of step on the way), Objects in order, Joins and filters, Not read.

## Limits

One run takes 400 files and 4 million characters. A statement with more than 60 brackets or `CASE` inside each other, or more than 400 terms in one chain, is not read. An answer
holds at most 40,000 steps, and says so when columns are left out.

## Switch off

`/trace`, `/trace/worker.js`, `/trace/engine.zip` and `/static/trace/` are the site's 404, and `/check`, its worker, its engine and the
site's asset version are byte for byte as without the round.

## The parser

sqlglot 30.41.0, MIT, 0.9 MB, pure Python, vendored as a wheel. The server never imports it, and it is no dependency of the package. To change the version:
put the new wheel in `static/trace/`, change its name in `page.py`, `worker.js` and the notices, its sum in `README.txt`, and run
`tests/test_collin1_column_trace.py`: `engine.py` uses parts of the parser that a new version may move.
