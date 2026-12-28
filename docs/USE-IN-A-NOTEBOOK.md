# Use Krusgraph in your own Fabric notebook

For a data engineer who has a lakehouse and has not seen Krusgraph before. You import one Python package, `fabric_backend`,
and it works out how your tables fit together: which column is the key of each table, and which column points at which
table. It names the rule behind every answer, counts the answers on your rows, and writes drafts from them. You do not
need an account with us, and no step on this page calls krusgraph.com.

Another page, [NOTEBOOKS.md](NOTEBOOKS.md), is about the notebooks that Krusgraph *drafts*. This one is about a notebook
*you* write.

**What has been run.** On 27 December 2026 the first line in step 2 installed the package on Python 3.12 and 3.13, and was
refused on 3.11. The code in steps 3 to 7 ran on a local Spark 4.1 with Delta Lake 4.2 and Python 3.13, on the synthetic
shop. Step 8 ran against a local stand-in for the SQL analytics endpoint, and step 9 against invented answers from Fabric.
A test takes the code from this page and runs it again on every change (`tests/test_nbdoc1_notebook_guide.py`,
`tests/test_spark_notebooks.py`). **This page has not been run in a Fabric workspace yet**; the check to do there is in
[LIVE-TEST.md](LIVE-TEST.md) (NBDOC1). What it says about Fabric was read on Microsoft Learn on 27 December 2026 and is
linked where it is used.

## 1. Choose the notebook

The package needs **Python 3.12 or later** (`requires-python` in `pyproject.toml`). The notebook decides which Python you have:

| Notebook | Python | Use this page? |
| --- | --- | --- |
| PySpark, Fabric Runtime 2.0 (the default for new workspaces) | 3.13 | Yes, steps 2 to 7 |
| Python notebook, no Spark, kernel 3.12 (the default) | 3.12 | Yes, with step 8 in place of step 3 |
| Python notebook, kernel 3.10 or 3.11 | 3.10, 3.11 | No. Switch the kernel to 3.12 |
| PySpark, Fabric Runtime 1.3 | 3.11 | No. The installation stops |

Sources: [runtimes](https://learn.microsoft.com/en-us/fabric/data-engineering/runtime),
[Python notebooks](https://learn.microsoft.com/en-us/fabric/data-engineering/using-python-experience-on-notebook). To run
one notebook on Runtime 2.0 without changing the workspace, create an environment with that runtime and attach it to the
notebook ([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/runtime-2-0)). If you change the runtime of the
whole workspace instead, check its other notebooks first: they change too.

Then attach your lakehouse to the notebook as its default lakehouse.

## 2. Install the package

Put this in the first cell, and replace `<commit>`:

<!-- check: pip -->
```python
%pip install "fabric-backend[deploy] @ https://github.com/Krusmaster/fabric-backend/archive/<commit>.zip"
```

- **`<commit>`** is the version you choose. Open the
  [list of commits](https://github.com/Krusmaster/fabric-backend/commits/main), take the newest (an older one works from
  the commit that added this page), and copy its full 40-character id. The same id gives the same code each time, so your
  notebook changes only when you change the id.
- **The package is not on PyPI**, so `%pip install` with the name alone does not find it.
- **Keep the quotation marks.** The line has spaces and brackets in it.
- **`[deploy]`** adds the `requests` package, which only step 9 uses.
- **It is a large download**, about 265 MB, because the package also holds the website with its films.

A released version has a tag, and `v0.8.1` or later works here: use `.../archive/refs/tags/v0.8.1.zip` in place of
`.../archive/<commit>.zip` when it is in the [list of tags](https://github.com/Krusmaster/fabric-backend/tags). Do not use `v0.8.0`: it is
older than this page and lacks `in_notebook` and later safety checks.

You can also install with Git. This line gives the same package, but Git fetches the whole repository at that commit,
about 2.1 GB:

<!-- check: pip -->
```python
%pip install "fabric-backend[deploy] @ git+https://github.com/Krusmaster/fabric-backend@<commit>"
```

In a PySpark notebook, `%pip` restarts Python, so variables from earlier cells are gone. In a Python notebook it does not;
if an import still finds an older version, run `notebookutils.session.restartPython()`. The installation lasts for the
session, and `%pip` is off by default when a pipeline runs the notebook
([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/library-management)). For a pipeline, or for several
notebooks, use an environment instead.

### In a Fabric environment

An environment keeps the package installed for every PySpark notebook it is attached to. Learn describes three sources
for a Python library: a public repository (PyPI or Conda), a private repository or feed, and a custom library that you
upload as a `.whl` file ([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/environment-manage-library)).
It names no Git address, so upload a wheel.

The full wheel is about 230 MB, which may be too large. Learn's pages disagree on the limit of the upload API: 100 MB on
[one](https://learn.microsoft.com/en-us/rest/api/fabric/environment/staging/upload-custom-library) and 200 MB on
[another](https://learn.microsoft.com/en-us/fabric/data-engineering/environment-public-api), and we found no figure for
the portal. So make a small wheel, about 12 MB, from the package you just installed. It has the same code without the
website's films:

<!-- run: wheel -->
```python
from fabric_backend import in_notebook

print(in_notebook.small_wheel("/lakehouse/default/Files/krusgraph"))
```

1. Download the file from **Files** in the lakehouse.
2. Open the environment, and choose Runtime 2.0.
3. Under **Custom** libraries, upload the file. Then save and publish.
4. Attach the environment to your notebook. You no longer need the `%pip` cell.

The small wheel also helps where the workspace may not reach the internet: upload it, and nothing is fetched from GitHub.
A Python notebook cannot use an environment
([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/using-python-experience-on-notebook), "Known
limitations"). There, put the small wheel in the notebook's built-in resources folder and install it with
`%pip install "builtin/<file name>"`.

## 3. Read a plan

The plan is the list of keys and relationships. This reads the names and types of tables and columns. It reads no rows
and creates nothing:

<!-- run: spark -->
```python
import fabric_backend as fb

p = fb.plan_from(spark=spark, schema="shop")
print(p.summary())
```

<!-- output -->
```text
7 tables, 6 with keys, 6 relationships
no key (query only; can reference others, cannot be referenced): audit_log
```

`schema` is the schema's name as the lakehouse explorer shows it. In a lakehouse without schemas, or for `dbo`, leave it
out. For another lakehouse than the attached one, add `database="other_lakehouse.shop"`.

No tables of your own yet? `from fabric_backend import seed; seed.seed(spark, "shop")` **writes** the seven synthetic
tables used here to a schema named `shop`, and replaces tables with the same names. Use an empty lakehouse.

Now look at what was found:

<!-- run: spark -->
```python
for table, (columns, rule) in p.keys.items():
    print(f"{table}: {' + '.join(columns)}  [{rule}]")
print()
for r in p.relationships:
    print(f"{r.source}.{' + '.join(r.source_cols)} -> {r.target}.{' + '.join(r.target_cols)}  [{r.rule}]")
```

<!-- output -->
```text
addresses: address_id  [K2]
categories: id  [K2]
customers: customer_id  [K2]
orders: order_id  [K2]
products: product_id  [K2]
order_items: order_id + line_no  [K5]

addresses.customer_id -> customers.customer_id  [R1]
audit_log.customer_id -> customers.customer_id  [R1]
order_items.order_id -> orders.order_id  [R1]
order_items.product_id -> products.product_id  [R1]
orders.customer_id -> customers.customer_id  [R1]
products.category_id -> categories.id  [R1]
```

How to read it:

- **A key** is the column, or the columns together, that should have a different value on every row. `order_items` needs
  two: the order and the line number.
- **A relationship** goes from the table that holds the reference to the table it points at. Many orders point at one
  customer.
- **The code in brackets is the rule.** `K2` means that the column is named as a key, such as `order_id` in `orders`.
  `R1` means that a column is named after another table. `print(fb.infer.RULES["K2"])` gives the wording of a rule.
- **`audit_log` has no key.** No name in it looks like one. It can point at other tables; nothing can point at it.
- **`p.ambiguous`** lists columns that could point at two tables. They are reported and left out, not guessed.

These answers come from names. A name can be wrong, so correct the plan first and then count it.

## 4. Correct the plan

`orders.ship_to_id` is missing from the list above, because no table is named after it. You know that it is an address, so
say so. `keys` works the same way for a key the names got wrong or did not find:

<!-- run: spark -->
```python
my_keys = {"order_items": ["order_id", "line_no"]}
my_links = [{"source": "orders", "source_cols": ["ship_to_id"],
             "target": "addresses", "target_cols": ["address_id"]}]

p = fb.plan_from(spark=spark, schema="shop", keys=my_keys, confirmed=my_links)
print(p.summary())
```

<!-- output -->
```text
7 tables, 6 with keys, 7 relationships
no key (query only; can reference others, cannot be referenced): audit_log
```

Your answers come before the rules, and carry the rule `K1` or `confirmed`. Keep `my_keys` and `my_links` in the
notebook: the plan is made again on every run, and they are your decisions. A misspelled table or column stops with a
message that names it.

## 5. Count the plan on your rows

This is the step that tells you whether the plan holds. It reads whole tables, so on large ones it uses capacity:

<!-- run: spark -->
```python
from fabric_backend import evidence, in_notebook

run_sql = in_notebook.spark_sql(spark)
checks = evidence.validate(p, run_sql)
print(checks["summary"])
for c in checks["keys"] + checks["relationships"]:
    print(c.get("table") or f"{c['source']} -> {c['target']}", "|", " + ".join(c["columns"]), "|", c["verdict"])
```

<!-- output -->
```text
6 of 6 keys unique, 7 of 7 relationships hold without orphans
addresses | address_id | unique in all 17 rows
categories | id | unique in all 3 rows
customers | customer_id | unique in all 10 rows
order_items | order_id + line_no | unique in all 134 rows
orders | order_id | unique in all 60 rows
products | product_id | unique in all 8 rows
orders -> addresses | ship_to_id | holds for all 60 rows with a value
addresses -> customers | customer_id | holds for all 17 rows with a value
audit_log -> customers | customer_id | holds for all 40 rows with a value
order_items -> orders | order_id | holds for all 134 rows with a value
order_items -> products | product_id | holds for all 134 rows with a value
orders -> customers | customer_id | holds for all 60 rows with a value
products -> categories | category_id | holds for all 8 rows with a value
```

An *orphan* is a row that points at something that is not there, such as an order for a customer who does not exist. The
answer holds counts, not rows. This is what a wrong key looks like:

<!-- run: spark -->
```python
wrong = fb.plan_from(spark=spark, schema="shop", keys={"addresses": ["customer_id"]})
print(evidence.validate(wrong, run_sql, tables=["addresses"])["keys"][0]["verdict"])
```

<!-- output -->
```text
not unique: 7 duplicate rows (10 distinct values in 17 rows)
```

A few things to know:

- At most 60 items are counted in one call. With more, the summary says so; give `max_items=200`, or `tables=[...]`.
- `checks["not_counted"]` is there when a counting query failed, with the reason. An item that was not counted is not
  confirmed.
- `checks["amount_levels"]["findings"]` lists amounts that a join would repeat, which is how a total comes out too large.
- Counts say that the data agrees with the plan today. They do not say what a column means.

## 6. Draft a model, views and an ontology

A draft is text. Nothing is created in Fabric:

<!-- run: spark -->
```python
from fabric_backend import gold, semantic_model, silver

source = {"item_name": "my_lakehouse", "schema": "shop", "schemas_enabled": True,
          "sql_endpoint": "<SQL connection string of the lakehouse>", "sql_db": "my_lakehouse"}

model = semantic_model.draft(p, source, "shop_model", validation=checks)["parts"]
silver_notebook = silver.notebook_source(silver.spec(p, source))
gold_views = gold.statements(gold.spec(p, source))
ontology = fb.ontology_files(p, "shop", workspace_id="<workspace id>", item_id="<lakehouse id>",
                             item_name="my_lakehouse", schema="shop", schemas_enabled=True)

print(model["definition/relationships.tmdl"].split("\n\n")[0])
print([v["name"] for v in gold_views])
```

<!-- output -->
```text
relationship c4258291-c252-5bb7-b727-7ba6a79ae904
	fromColumn: orders.ship_to_id
	toColumn: addresses.address_id
['gold.audit_log', 'gold.order_items', 'gold.orders']
```

| Draft | What it is | What to do with it |
| --- | --- | --- |
| `model` | A Direct Lake semantic model in TMDL, one text per file | Put it in a Git-connected workspace, or read it next to a model you have |
| `silver_notebook` | A PySpark notebook that writes clean copies of the tables to a schema `silver` | Read it, then run it. It writes tables |
| `gold_views` | One `CREATE OR REPLACE MATERIALIZED LAKE VIEW` statement per fact table, in Spark SQL | Run them after the silver notebook: they read the tables in `silver`. A view with the same name is replaced |
| `ontology` | A Fabric IQ ontology (preview): its definition and a Turtle file | Read the `README.generated.md` in it |

`schemas_enabled` is `True` for a lakehouse created with schemas. Without schemas there are no materialized lake views, and
`gold.spec` stops and says so. Columns that look like personal data by name are left out of the gold views.

## 7. Keep the drafts as files

<!-- run: spark -->
```python
folder = "/lakehouse/default/Files/krusgraph"

files = {f"shop_model/{path}": text for path, text in model.items()}
files["silver_notebook.py"] = silver_notebook
files["gold_views.sql"] = ";\n\n".join(v["sql"] for v in gold_views) + ";\n"
files.update(ontology)
written = in_notebook.write_files(files, folder)
print(len(written), "files under", folder)
```

The files are then under **Files** in the lakehouse. A file with the same name is replaced. `/lakehouse/default` is there
when a default lakehouse is attached.

## 8. A Python notebook without Spark

A Python notebook has no `spark`. It reads the same tables through the SQL analytics endpoint, or a warehouse. Microsoft's
`notebookutils.data` (preview) makes the connection
([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/using-python-experience-on-notebook), "Data
utilities"):

<!-- run: sql -->
```python
import fabric_backend as fb
from fabric_backend import evidence, in_notebook

connection = notebookutils.data.connect_to_artifact("my_lakehouse")
run_sql = in_notebook.tsql(connection)

p = fb.plan_from(execute=run_sql, schema="shop")
checks = evidence.validate(p, run_sql)
print(p.summary())
print(checks["summary"])
```

<!-- output -->
```text
7 tables, 6 with keys, 6 relationships
no key (query only; can reference others, cannot be referenced): audit_log
6 of 6 keys unique, 6 of 6 relationships hold without orphans
```

Leave `schema` out for a lakehouse without schemas: the endpoint shows its tables in `dbo`, which is the default. Steps 4, 6 and 7 are the same, with `execute=run_sql` in place of `spark=spark`. In a
warehouse, keys that are declared are read too, and come out with the rules `K0` and `R0`. New tables can take a while to
show on the SQL analytics endpoint; if one is missing, refresh the endpoint's metadata in the portal
([Learn](https://learn.microsoft.com/en-us/fabric/data-warehouse/sql-analytics-endpoint-performance)).

## 9. Create something in Fabric

So far nothing has been created. `fb.create` makes one item from the plan: an API for GraphQL. Start with the dry run:

<!-- run: fabric -->
```python
target = dict(workspace="<workspace id>", source="my_lakehouse", name="shop_api",
              spark=spark, schema="shop", keys=my_keys, confirmed=my_links)

draft = fb.create(**target, dry_run=True)
print(draft["plan"].summary())
print(draft["definition"]["displayName"])
```

<!-- output -->
```text
7 tables, 6 with keys, 7 relationships
no key (query only; can reference others, cannot be referenced): audit_log
shop_api
```

**The dry run creates nothing, but it does call Fabric**: it looks up the lakehouse in the workspace with your sign-in. The
workspace id is the part after `/groups/` in the address of the workspace.

**The next cell creates the item.** `dry_run` is `False` when you leave it out. If an API for GraphQL with that name exists,
its definition is replaced, so choose a new name the first time:

<!-- run: fabric -->
```python
made = fb.create(**target)
print(made["result"]["status"], made["result"]["mode"])
print(made.get("card", made["result"]))
```

`card` has the address of the API and what is left to do in the portal. The API is read-only unless you give
`writable=True`, which has no effect on a lakehouse. To take the item away, delete it in the workspace.

The library has one creating call. The semantic model, the report, the ontology, the notebooks and the pipeline are
created by the hosted connector ([below](#when-the-hosted-connector-is-the-better-choice)).

## Permissions and sign-in

You do not sign in to Krusgraph. The code runs with the identity of the notebook: you, when you press Run; the person who
last changed the pipeline, in a pipeline; the person who last changed the schedule, in a schedule
([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/how-to-use-notebook), "Security context of running
notebook").

| Step | What that identity needs |
| --- | --- |
| Read a plan, count it (3 to 5, 8) | Read access to the tables |
| Write the drafts as files (7) | Write access to the lakehouse |
| Dry run (9) | *Viewer* in the workspace and *read* on the lakehouse ([list items](https://learn.microsoft.com/en-us/rest/api/fabric/core/items/list-items), [get lakehouse](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/items/get-lakehouse)) |
| Create (9) | *Contributor* in the workspace, on a Fabric capacity ([Learn](https://learn.microsoft.com/en-us/rest/api/fabric/graphqlapi/items/create-graphqlapi)) |

Only step 9 uses a token. The library asks the notebook for one, `notebookutils.credentials.getToken`, for Fabric's REST
API. It is kept in memory for the call, and is not printed or written. Learn documents the short name `pbi` for this; to
use that, add `token_provider=lambda: notebookutils.credentials.getToken("pbi")` to `target`. Under a service principal
that token has a limited list of permissions, and an API for GraphQL is not on it, so expect the create to be refused
there ([Learn](https://learn.microsoft.com/en-us/fabric/data-engineering/notebookutils/notebookutils-credentials)).

## What leaves the notebook

- **Installing** fetches the package from github.com and `requests` from PyPI.
- **Steps 3 to 8** send queries to your own Spark session or SQL analytics endpoint. Nothing goes to us or to an AI model.
- **Step 9** sends to Fabric's REST API, `api.fabric.microsoft.com`: the names of tables, columns and relationships, and no
  rows.
- **What you print** stays in the notebook's output, and others with access to the notebook can read it.

## When something stops

| What you see | Why | What to do |
| --- | --- | --- |
| `requires a different Python: 3.11.… not in '>=3.12'` | Runtime 1.3, or a Python notebook on 3.11 | Runtime 2.0 or kernel 3.12 (step 1) |
| `No matching distribution found for fabric-backend` | The line has no address; the package is not on PyPI | Use the whole line in step 2 |
| `HTTP error 404` while installing | The commit is cut short or misspelled | Copy the full id again |
| `git clone … did not run successfully` | `[deploy]` stands after the address, or Git cannot reach GitHub | Write `"fabric-backend[deploy] @ …"`, as in step 2 |
| The installation cannot reach github.com | The workspace limits outbound access | Upload the small wheel (step 2) |
| `cannot import name 'in_notebook'` | A version from before this page | Choose a later commit, and restart Python |
| `0 tables, 0 with keys, 0 relationships`, or `nothing to create` | The tables are in another schema, or no lakehouse is attached | Read the next line: it names the schema that was read, and in a PySpark notebook the schemas Spark can see. Give `schema=`, or attach the lakehouse |
| `[SCHEMA_NOT_FOUND]` | No schema with that name in the attached lakehouse | Check the name in the explorer |
| `PlanInputError: keys: column … is not in table …` | A misspelled name in `keys` or `confirmed` | Correct the name in the message |
| `object has no attribute 'get'`, or `Attribute 'get' is not supported` | `validate` was given a function that returns plain rows | Use `in_notebook.spark_sql(spark)` or `in_notebook.tsql(connection)` |
| `name 'spark' is not defined` | A Python notebook | Step 8 |
| `no lakehouse/warehouse/SQL database named …` | The name or the workspace id is wrong, or you cannot see the item | Check both in the portal |
| `401` or `403` in step 9 | The identity lacks the role | See the table above |

## When the hosted connector is the better choice

Use the notebook when you want code in your own repository, a check in a pipeline, or nothing outside your tenant.

Use the [hosted connector](https://krusgraph.com/docs/get-started/connect) when:

- you would rather ask in a chat than write Python;
- you want the semantic model, the report, the ontology, the notebooks or the pipeline created for you, each after a dry
  run;
- you are on Runtime 1.3, or may not install packages;
- people who do not open notebooks should take part in the decisions.

Both use the same rules, so the same tables, answers and version give the same plan.

## Licence

The code is source-available under the Business Source License 1.1, which lets you use it in production for your own
organisation's data: [LICENSING.md](LICENSING.md) says what you may do and what needs a commercial licence.
