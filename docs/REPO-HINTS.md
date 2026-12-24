# Repo hints: keys and links your own repository declares

Round SCAN2, 22 December 2026. Status: **Experimental**, off by default (operator setting `KRUSGRAPH_REPO_HINTS=1`).
Unit-tested on the synthetic shop and on the shop with planted faults (SQLite); not run on a team's repository.
Krusgraph is independent: it is not affiliated with dbt Labs or Microsoft. "dbt", "TMDL" and "Power BI" name their
formats as their public documentation does.

**Why.** A team's dbt project and Power BI model already say what the team believes about its tables: a column is
unique and never empty, a column points at another table. Krusgraph reads those files and puts what they declare into
the plan, with the file and the line, and then counts each one against the rows like every other key and link. A
declaration is not a count: the answer shows what the code says next to what the data says, and a person decides.

## 1. What is read

`fabric_backend/repo_hints.py` reads, and nothing else:

| File | What | Becomes |
| --- | --- | --- |
| dbt schema files (`*.yml`, `*.yaml`) | per column on `sources` and `models`: `unique` and `not_null` together | a key |
| | `relationships` (`to: ref('…')` or `to: source('…', '…')`, `field`) | a link |
| | `accepted_values` | listed with the number of values, not counted in this round |
| | `tests:` or `data_tests:`, with or without an `arguments:` block; `config: where`, `enabled`, `severity` | a test with `where` or `enabled: false` is listed, never put in the plan |
| | `sources:` with `schema` and `identifier` | which table a source table is |
| | `exposures:` with `depends_on` | listed |
| `dbt_project.yml` | `name`, `require-dbt-version` | listed |
| TMDL (`*.tmdl`), read with `model_compare.from_tmdl` | relationships (both ends, cardinality, active) | a link from the many side; many-to-many is listed, not put in the plan |
| | columns marked `isKey` | a key |

A model table and column are matched through the source table and column they read (`entityName`, `sourceColumn`).
Everything else in a file (other tests, model-level tests, `constraints`, `semantic_models`, `metrics`, ...) is listed
under `not_read` with its file and line. A dbt test is read from the YAML only: when `to:` is anything but exactly
`ref('…')` or `source('…', '…')` it is "not read", because Jinja is never rendered.

## 2. Names

A declaration is matched to a table of the source by its name, strongest first: the same name (any case); the same
without separators; the name without its kind and layer words (`stg_shop__customers` is `customers`: dbt's
`stg_<source>__<entity>` naming; `fct_`, `dim_`, `int_`, `base_`, `bronze_` ...); then singular or plural. A source
table is matched by its `identifier`. Columns match by name, any case, then without separators. Two tables at the same
strength, or a column the table does not have, are listed under `unmatched` with why: a staging model may rename a
column, and the model's SQL is not read.

## 3. Where the rule sits

Every key and link from the repo has the rule **"repo declaration"**, and its `declared_in` lists each file and line
(`dbt test relationships models/staging/_stg_models.yml:7`). The upper rule wins:

1. what the database declares (K0, R0);
2. the caller's `keys` and `confirmed` (K1, confirmed) and the team's decisions ("decided", [DECISION-RULES.md](DECISION-RULES.md));
3. the system's own metadata: CSN ([SAP-CSN.md](SAP-CSN.md)), SAP DDIC, Dataverse, Snowflake and Databricks metadata;
4. **repo declaration**;
5. the knowledge packs ("SAP pack");
6. the name rules K2-K5, R1-R4, then the counted K6, R5, R6.

A declaration that a rule above it says the same as is listed under `agrees`; one it contradicts, under `not_applied`
with that rule. Two different keys declared for one table, or one column declared to point at two tables, are left to
a person. A link whose `field` is not the target's whole key in the plan is not a key join and is listed. Three files
saying the same thing raise nothing: there are no scores.

## 4. Code says, data says

`validate_plan` counts every key and link of the plan, the repo's included. With `repo_hints`, its answer gets `repo`:

| Field | What |
| --- | --- |
| `code_says` | the declaration in words ("customer_id is unique and never empty") |
| `declared_in`, `declared_on` | the files and lines, and the dbt model or source or model table it was declared on |
| `counted_on` | the table the rows were counted in |
| `data_says`, `counts` | the verdict and its numbers (rows, distinct, NULL; rows with a value, orphans) |
| `status` | held, did not hold, or not counted |
| `why_they_can_differ` | for one that did not hold: declared on X, counted on Y (a model can filter or de-duplicate rows the table still holds); the files' age is not known; dbt's `relationships` leaves out empty values, and so does the count |

"Did not hold" means the rows differ from what the files declare; it does not say which one is right.

## 5. The tools

With `KRUSGRAPH_REPO_HINTS=1` on the server:

- `analyze_repo` reads `files` (`{path: text}`); on the local stdio server also `repo_path`, a folder on that machine.
  With `workspace` and `source` (hosted) or `schema` (local) it matches the names to the source's tables. It answers
  what was read, every declaration with file and line, what was not read and why, and `hints`.
- `plan_backend` and `validate_plan` take `repo_hints`: the `hints` object from `analyze_repo`. The service keeps no
  state, so the client passes the object on. Off, the parameter is not listed and is ignored.

`analyze_repo` is not in the default listing; `KRUSGRAPH_ADVANCED_TOOLS=1` lists it. A plan without `repo_hints` is
exactly the plan it was before.

## 6. Privacy

- **Never opened**, by name, before anything is read: `profiles.yml` and every `profiles*.yml` (dbt's connection file
  can hold a password), `.env` and `.env.*`, key and certificate files (`*.pem`, `*.key`, `*.pfx`, ...), and anything
  under `seeds/` (data files), `target/` (compiled SQL and the manifest), `logs/`, `dbt_packages/` and `.git/`. Hidden
  folders are not entered. A file over 512 KB is not opened; at most 2000 files and 16 MB of text are read in a call.
- **Nothing runs**: not dbt, not Jinja, not a macro. Links are not followed in a local folder.
- **Answers** hold names, paths, line numbers, rules and counts. Never a file's text: the values of `accepted_values`
  are counted, not repeated. The log holds counts only.
- **Nothing is kept** after the call. With `files`, the files pass through your own AI client on the way, which is your
  choice; with `repo_path`, on the local server, they are read on your machine.

## 7. YAML

The package has no run dependencies, and pyyaml is a test dependency only, so dbt files are read by a restricted
reader in `repo_hints.py`: block mappings and lists, plain and quoted values, flow lists and maps over one or more
lines, `|` and `>` text (skipped, never read). Anchors, aliases, tags and several documents in one file are refused, and
the file is listed as not read with the line. The reader builds plain data and runs nothing. The tests compare it with
pyyaml's `safe_load` on every YAML file Krusgraph's own dbt project draft writes.

## 8. Not in this round

`manifest.json`, model SQL, Jinja, a Fabric Git export folder as a whole, suggestions (missing tests as a patch),
upload in /app, and any GitHub or Azure DevOps API. No new sign-in scope is asked for.
