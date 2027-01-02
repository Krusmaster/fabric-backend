"""The generated notebooks run for real on a local Spark session: the silver notebook against the shop seed with
duplicates and broken references (it must agree with silver.simulate), and the drift monitor two nights in a row.
Skipped when PySpark is not installed; CI's `notebooks` job installs PySpark 4.0.1 with Java 17 and runs it, and it ran in
the sandbox on 26 October 2026 with PySpark 4.0.1 and Java 21:

    python -m pytest -q --noconftest tests/test_spark_notebooks.py

Only pure modules are imported here (no MCP server), so a PySpark environment without the server's dependencies runs it.
Delta is not available in a local Spark; the notebooks' TABLE_FORMAT parameter (and the monitor's save) use parquet here."""
import datetime
import json

import pytest

from fabric_backend import monitor, seed, silver
from fabric_backend.graphql import decode, definition
from fabric_backend.infer import plan
from silver_cases import EXPECTED_QUARANTINE, GIVEN_KEYS, seed_rows

pytest.importorskip("pyspark")
requests = pytest.importorskip("requests")

INFO = dict(workspace_id="11111111-1111-1111-1111-111111111111", item_id="lh-1", item_name="shop_lh", item_kind="Lakehouse",
            schema="shop", schemas_enabled=True)
WS = INFO["workspace_id"]
SRC = {"workspace_id": WS, "item_id": "lh-1", "item_name": "shop_lh", "schema": "shop", "schemas_enabled": True, "sql_db": "shop_lh",
       "source_id": "ep-1", "source_type": "SqlAnalyticsEndpoint"}


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def shop_plan(confirmed=None, keys=None):
    return plan(seed.schema("shop"), keys, confirmed)


def test_generated_notebook_runs_in_pyspark_and_matches_the_python_steps(tmp_path):
    pyspark = pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-silver-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "2").getOrCreate())
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        data = seed_rows()
        for t, rows in data.items():
            spark.createDataFrame([tuple(r.values()) for r in rows], seed.SCHEMAS[t]).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        # n208: the seed's duplicate customers and orders leave silver on a given key (K1); a guessed one keeps them
        s = silver.spec(shop_plan(keys=GIVEN_KEYS), INFO, order_by={"orders": "order_date"})
        cells = silver.cells(s)

        def run(overrides: str):
            ns = {"spark": spark}
            for kind, code in cells:
                if kind == "markdown":
                    continue
                exec(compile(code, "<notebook>", "exec"), ns)
                if kind == "parameters":
                    exec(overrides, ns)                       # what a pipeline's parameter cell does
            return ns

        before = {t: spark.read.table(f"shop.{t}").count() for t in data}
        run('TABLE_FORMAT = "parquet"')                       # no Delta in a local Spark; Fabric keeps "delta"
        expected = silver.simulate(s, data)
        for t in data:
            assert spark.read.table(f"silver.{t}").count() == len(expected["silver"][t]), t
            assert spark.read.table(f"shop.{t}").count() == before[t], t                     # the source is unchanged
        q = spark.read.table("silver.krusgraph_quarantine")
        got = {(r["source_table"], r["rule"], r["reason"]): r["count"] for r in q.groupBy("source_table", "rule", "reason").count().collect()}
        assert got == EXPECTED_QUARANTINE
        assert spark.read.table("silver.orders").filter("order_id = 100").collect()[0]["order_date"] == datetime.date(2026, 12, 1)
        assert json.loads(q.filter("source_table = 'orders' and rule = 'R1'").collect()[0]["row_json"])["customer_id"] == 77
        first = sorted(map(tuple, spark.read.table("silver.orders").collect()))
        run('TABLE_FORMAT = "parquet"')                       # idempotent: the same tables again, quarantine not doubled
        assert sorted(map(tuple, spark.read.table("silver.orders").collect())) == first
        assert spark.read.table("silver.krusgraph_quarantine").count() == sum(EXPECTED_QUARANTINE.values())
        # the run-time guards: the source schema as SILVER_SCHEMA, and a schema holding someone else's table
        with pytest.raises(ValueError, match="is a source table"):
            run('TABLE_FORMAT = "parquet"; SILVER_SCHEMA = "shop"')
        spark.sql("CREATE SCHEMA IF NOT EXISTS other")
        spark.createDataFrame([(1,)], "x int").write.format("parquet").saveAsTable("other.customers")
        with pytest.raises(ValueError, match="was not written by this notebook"):
            run('TABLE_FORMAT = "parquet"; SILVER_SCHEMA = "other"')
        assert spark.read.table("other.customers").count() == 1 and not spark.catalog.tableExists("other.orders")
        assert {t: spark.read.table(f"shop.{t}").count() for t in data} == before
        # a notebook for another source never overwrites this one's silver tables or quarantine
        other_cells = silver.cells(silver.spec(shop_plan(keys=GIVEN_KEYS), dict(INFO, item_id="lh-2"), order_by={"orders": "order_date"}))
        ns = {"spark": spark}
        with pytest.raises(ValueError, match="was not written by this notebook"):
            for kind, code in other_cells:
                if kind != "markdown":
                    exec(compile(code, "<notebook>", "exec"), ns)
                    if kind == "parameters":
                        exec('TABLE_FORMAT = "parquet"', ns)
        assert sorted(map(tuple, spark.read.table("silver.orders").collect())) == first
        # a table that points at itself: the rows under a quarantined manager follow it, as in silver.simulate
        from fabric_backend.schema import Column, Schema, Table
        spark.sql("CREATE SCHEMA IF NOT EXISTS hr")
        rows = [(1, "a", None), (2, "b", 1), (3, "c", 99), (4, "d", 3), (5, "e", 4)]
        spark.createDataFrame(rows, "employee_id int, name string, manager_id int").write.format("parquet").saveAsTable("hr.employees")
        sch = Schema(schema="hr")
        sch.tables["employees"] = Table("employees", [Column("employee_id", "int"), Column("name", "string"), Column("manager_id", "int")], schema="hr")
        hr = silver.spec(plan(sch, None, [{"source": "employees", "source_cols": ["manager_id"], "target": "employees", "target_cols": ["employee_id"]}]),
                         dict(INFO, schema="hr"), silver_schema="hr_silver")
        ns = {"spark": spark}
        for kind, code in silver.cells(hr):
            if kind != "markdown":
                exec(compile(code, "<notebook>", "exec"), ns)
                if kind == "parameters":
                    exec('TABLE_FORMAT = "parquet"', ns)
        assert sorted(r["employee_id"] for r in spark.read.table("hr_silver.employees").collect()) == [1, 2]
        assert spark.read.table("hr_silver.krusgraph_quarantine").count() == 3
    finally:
        spark.stop()


def _spark(tmp_path, name):
    from pyspark.sql import SparkSession
    return (SparkSession.builder.master("local[1]").appName(name)
            .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false")
            .config("spark.sql.shuffle.partitions", "2").getOrCreate())


def _installed(module):
    import importlib.util
    return importlib.util.find_spec(module) is not None


def _run_cells(spark, cells, overrides):
    ns = {"spark": spark}
    for kind, code in cells:
        if kind == "markdown":
            continue
        exec(compile(code, "<notebook>", "exec"), ns)
        if kind == "parameters":
            exec(overrides, ns)
    return ns


def test_n115_fix_suggestions_run_in_pyspark_with_the_counts_they_state(tmp_path):
    """Round n115: the silver draft with the fix suggestions in it stops before writing anything until the decisions are
    made, then ends with the counts the suggestions state and the Python steps reach; the source is unchanged."""
    from fabric_backend import evidence, fixes
    from silver_cases import sqlite_execute
    spark = _spark(tmp_path, "krusgraph-n115-test")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        data = seed_rows()
        for t, rows in data.items():
            spark.createDataFrame([tuple(r.values()) for r in rows], seed.SCHEMAS[t]).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        p = shop_plan()
        sug = fixes.suggest(p, evidence.validate(p, sqlite_execute(data)))
        s = silver.apply_fixes(silver.spec(p, INFO, order_by={"orders": "order_date"}), sug)
        cells = silver.cells(s)
        with pytest.raises(ValueError, match="ORPHANS: choose"):
            _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"')
        assert not spark.catalog.tableExists("silver.customers")                          # stopped before any write
        given = {f["silver"]["id"]: ("set_null" if "set_null" in [c["id"] for c in f["choices"]] else "quarantine")
                 for f in sug if f["kind"] == "choice"}
        before = {t: spark.read.table(f"shop.{t}").count() for t in data}
        _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"\n' + "\n".join(f"ORPHANS[{k!r}] = {v!r}" for k, v in given.items()))
        expected = silver.simulate(s, data, {"ORPHANS": given})
        for t in data:
            assert spark.read.table(f"silver.{t}").count() == len(expected["silver"][t]), t
            assert spark.read.table(f"shop.{t}").count() == before[t], t                     # the source is unchanged
        for f in sug:
            if f["finding"] == "key_not_unique":
                assert spark.read.table(f"silver.{f['table']}").count() == f["counts"]["after"]["silver_rows"]
        assert spark.read.table("silver.orders").filter("customer_id IS NULL").count() == 1      # set_null: kept, reference NULL
        q = spark.read.table("silver.krusgraph_quarantine")
        got = {(r["source_table"], r["reason"]): r["count"] for r in q.groupBy("source_table", "reason").count().collect()}
        want: dict = {}
        for x in expected["quarantine"]:
            want[(x["source_table"], x["reason"])] = want.get((x["source_table"], x["reason"]), 0) + 1
        assert got == want
    finally:
        spark.stop()


def test_n115_a_flat_amount_moves_to_its_header_table_in_pyspark(tmp_path):
    from fabric_backend import fixes
    from fabric_backend.schema import Column, Schema, Table
    spark = _spark(tmp_path, "krusgraph-n115-flat")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS x")
        rows = [(1, 1, 987654.32, 600.0), (1, 2, 987654.32, 400.0), (2, 1, 123457.89, 250.0), (3, 1, 55501.07, 777.13),
                (3, 2, 55501.07, 30.0), (3, 3, 55501.07, 31.0), (None, 1, 5.0, 5.0)]
        ddl = "order_id INT, line_no INT, order_amount DOUBLE, line_amount DOUBLE"
        spark.createDataFrame(rows, ddl).write.format("parquet").mode("overwrite").saveAsTable("x.order_lines")
        sch = Schema(schema="x")
        sch.tables["order_lines"] = Table("order_lines", [Column(c.split()[0], c.split()[1].lower()) for c in ddl.split(", ")], schema="x")
        p = plan(sch)
        e = {"table": "order_lines", "header_column": "order_id", "amount_column": "order_amount", "rows": 6, "header_values": 3,
             "repeated_header_values": 2, "differing_header_values": 0, "pattern": True, "sql": "SELECT 1"}
        s = silver.apply_fixes(silver.spec(p, dict(INFO, schema="x")), [fixes.for_flat_amount(e, "x")])
        _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
        level = spark.read.table("silver.order_lines_per_order_id")
        assert level.count() == 3 and round(sum(r["order_amount"] for r in level.collect()), 2) == round(987654.32 + 123457.89 + 55501.07, 2)
        lines = spark.read.table("silver.order_lines")
        assert lines.count() == 7 and "order_amount" not in lines.columns
        assert "order_amount" in spark.read.table("x.order_lines").columns                     # the source keeps it
        q = spark.read.table("silver.krusgraph_quarantine").collect()
        assert [r["rule"] for r in q] == ["flat amount"]
    finally:
        spark.stop()


def test_generated_monitor_runs_two_nights_in_pyspark(tmp_path, monkeypatch):
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    from fabric_backend import lineage
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-monitor-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false").getOrCreate())
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        for t, rows in seed.rows().items():
            spark.createDataFrame(rows, seed.SCHEMAS[t]).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        api_body = decode(definition(plan(seed.schema("shop")), "shop_api", WS, "ep-1", "SqlAnalyticsEndpoint"))
        monkeypatch.setattr(lineage, "rest_items", lambda ws, headers: [{"id": "api-1", "displayName": "shop_api", "type": "GraphQLApi"}])
        monkeypatch.setattr(lineage, "rest_graphql_definition", lambda ws, api_id, headers: api_body)
        monkeypatch.setattr(monitor, "save", (lambda real: lambda *a, **k: real(*a, **dict(k, fmt="parquet")))(monitor.save))
        sent, exits = [], []

        class Utils:
            class credentials:
                @staticmethod
                def getToken(audience):
                    assert audience == "pbi"
                    return "pbi-token"

            class notebook:
                @staticmethod
                def exit(value):
                    exits.append(json.loads(value))
        monkeypatch.setattr(requests, "post", lambda url, json=None, timeout=None: sent.append((url, json)) or Resp(200, {}))
        cells = monitor.notebook_cells(SRC)

        same_second = datetime.datetime(2026, 10, 26, 17, 40, 21, tzinfo=datetime.timezone.utc)

        def night(params: str):
            ns = {"spark": spark, "notebookutils": Utils}
            for kind, code in cells:
                if kind == "markdown" or code.startswith("%pip"):
                    continue                                       # the library is already importable here
                exec(compile(code, "<monitor>", "exec"), ns)
                if kind == "parameters":
                    exec(params, ns)
                if "RUN_AT =" in code:                             # every night in the same second, as when two runs follow
                    ns["RUN_AT"] = same_second                     # each other closely: the order must not hang on the clock
        night('webhook_url = "https://example.test/hook"')
        assert exits[-1]["first_run"] is True and sent == []                                   # a baseline, no message
        cust = spark.read.table("shop.customers").drop("country")
        cust.write.format("parquet").mode("overwrite").saveAsTable("shop.customers_tmp")
        spark.sql("DROP TABLE shop.customers")                     # the test's own source table, changed overnight
        spark.read.table("shop.customers_tmp").write.format("parquet").saveAsTable("shop.customers")
        spark.sql("DROP TABLE shop.customers_tmp")
        night('webhook_url = "https://example.test/hook"')
        assert exits[-1]["changed"] is True and len(sent) == 1
        url, message = sent[0]
        lines = [b["text"] for b in message["attachments"][0]["content"]["body"]]
        assert url == "https://example.test/hook" and lines[0].startswith("Drift monitor for shop_lh.shop: changes since ")
        assert "Column country in table customers disappeared — used by GraphQL API shop_api." in lines
        assert any("shop_api still maps shop.customers.country" in x for x in lines)
        assert spark.read.table("krusgraph.plans").count() == 2
        night('webhook_url = "https://example.test/hook"')
        assert exits[-1]["changed"] is False and len(sent) == 1                               # no change, no message
        assert sorted(r["run"] for r in spark.read.table("krusgraph.plans").collect()) == [1, 2, 3]
        # a plans table saved before the run column: the latest taken_at is still the last run
        old = [("lh-1/shop", "shop", same_second - datetime.timedelta(days=d), json.dumps({"night": d}), False, "{}") for d in (2, 1)]
        spark.createDataFrame(old, "source string, schema string, taken_at timestamp, plan_json string, changed boolean, counts string") \
            .write.format("parquet").saveAsTable("krusgraph.plans_before_run")
        assert monitor.load_last(spark, "krusgraph.plans_before_run", "lh-1/shop")[0] == {"night": 1}
    finally:
        spark.stop()


def test_gold_views_run_on_the_silver_tables_in_pyspark(tmp_path):
    """The gold views' SELECTs, with their rules applied as ON MISMATCH DROP does, over the silver tables the silver notebook
    wrote: open-source Spark has no CREATE MATERIALIZED LAKE VIEW, so the notebook's CREATE cells are recorded instead of
    run, and everything else (the guards, the SELECTs, the columns) runs for real."""
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    from fabric_backend import gold
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-gold-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "2").getOrCreate())
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        data = seed_rows()
        for t, rows in data.items():
            spark.createDataFrame([tuple(r.values()) for r in rows], seed.SCHEMAS[t]).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        s = silver.spec(shop_plan(keys=GIVEN_KEYS), INFO, order_by={"orders": "order_date"})
        ns = {"spark": spark}
        for kind, code in silver.cells(s):
            if kind != "markdown":
                exec(compile(code, "<notebook>", "exec"), ns)
                if kind == "parameters":
                    exec('TABLE_FORMAT = "parquet"', ns)
        expected = silver.simulate(s, data)["silver"]
        g = gold.spec(shop_plan(keys=GIVEN_KEYS), INFO)

        def execute(sql):
            return [r.asDict() for r in spark.sql(sql).collect()]
        for v in g["views"]:
            rows = gold.run_select(v, g, execute)
            assert len(rows) == len(expected[v["fact"]]), v["name"]                # silver is clean: no rule drops a row
            assert list(rows[0]) == [c["as"] for c in v["columns"]]
        # a row whose product is unknown is dropped by its rule, as ON MISMATCH DROP does
        spark.sql("CREATE SCHEMA IF NOT EXISTS silver_x")
        for t in data:
            df = spark.read.table(f"silver.{t}")
            if t == "order_items":
                df = df.unionByName(spark.createDataFrame([(100, 9, 999, 1.0)], seed.SCHEMAS[t]))
            df.write.format("parquet").mode("overwrite").saveAsTable(f"silver_x.{t}")
        gx = gold.spec(shop_plan(keys=GIVEN_KEYS), INFO, silver_schema="silver_x")
        items = next(v for v in gx["views"] if v["fact"] == "order_items")
        rows = gold.run_select(items, gx, execute)
        assert len(rows) == len(expected["order_items"]) and not any(r["product_id"] == 999 for r in rows)
        # the notebook: guards run for real, the CREATE statements are recorded
        real, created = spark.sql, []

        class Recording:
            catalog = spark.catalog

            def sql(self, text):
                if "MATERIALIZED LAKE VIEW" in text:
                    created.append(text.strip())
                    return real("SELECT 1")
                return real(text)
        nb = {"spark": Recording(), "display": lambda x: None}
        for kind, code in gold.cells(g):
            if kind != "markdown":
                exec(compile(code, "<notebook>", "exec"), nb)
        assert [c for c in created if c.startswith("--")] == [st["sql"] for st in gold.statements(g)]
        assert {t: spark.read.table(f"shop.{t}").count() for t in data} == {t: len(r) for t, r in data.items()}   # sources untouched
        nb = {"spark": Recording(), "display": lambda x: None}
        with pytest.raises(ValueError, match="source or silver"):
            for kind, code in gold.cells(g):
                if kind != "markdown":
                    exec(compile(code, "<notebook>", "exec"), nb)
                    if kind == "parameters":
                        exec('GOLD_SCHEMA = "silver"', nb)
    finally:
        spark.stop()


def test_pipeline_check_notebook_runs_after_silver_and_gold_in_pyspark(tmp_path):
    """n110: the pipeline's last step, the check notebook, on a local Spark: the silver notebook writes the silver tables,
    the gold views' SELECTs with their rules stand in for the materialized lake views (open-source Spark has none), and the
    check notebook's own cells count keys, orphans, rows and sums with spark.sql. It passes on what the steps produce, and
    raises, which fails the notebook and so the pipeline run, when a gold view repeats a row, and with a readable message
    on an orphan and a gold sum mismatch.
    n140: the notebook is self-contained (the first live run failed importing a pipeline module the published release did
    not have): every cell runs as written, with no %pip to skip, and an import of fabric_backend fails the test."""
    pytest.importorskip("pyspark")
    import builtins
    from pyspark.sql import SparkSession
    from fabric_backend import gold, notebook, pipeline
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-pipeline-check-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "2").getOrCreate())
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        for t, rows in seed_rows().items():
            spark.createDataFrame([tuple(r.values()) for r in rows], seed.SCHEMAS[t]).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        s = silver.spec(shop_plan(keys=GIVEN_KEYS), INFO, order_by={"orders": "order_date"})
        ns = {"spark": spark}
        for kind, code in silver.cells(s):
            if kind != "markdown":
                exec(compile(code, "<notebook>", "exec"), ns)
                if kind == "parameters":
                    exec('TABLE_FORMAT = "parquet"', ns)
        g = gold.spec(shop_plan(keys=GIVEN_KEYS), INFO)
        spark.sql("CREATE SCHEMA IF NOT EXISTS gold")
        for v in g["views"]:
            spark.sql(f"SELECT * FROM ({gold.select_sql(v, g['silver_schema'])}) AS v WHERE "
                      + (" AND ".join(f"({c['check']})" for c in v["constraints"]) or "1 = 1")).write.format("parquet").saveAsTable(v["name"])
        text = pipeline.check_source(pipeline.check_spec(shop_plan(keys=GIVEN_KEYS), s, g), "shop_lh.shop")
        assert "%pip" not in text and "fabric_backend" not in text

        def guarded(name, *a, **k):
            if name.split(".")[0] == "fabric_backend":
                raise ImportError(f"the check notebook imported {name}")
            return builtins.__import__(name, *a, **k)

        def run(run_id="run-1"):
            nb = {"spark": spark, "__builtins__": dict(vars(builtins), __import__=guarded)}
            for kind, code in notebook.parse(text):
                if kind != "markdown":
                    exec(compile(code, "<pipeline_shop_check>", "exec"), nb)
                    if kind == "parameters":                     # n200: what the pipeline sets; no Delta in a local Spark
                        exec(f'TABLE_FORMAT = "parquet"; RUN_ID = "{run_id}"', nb)
            return nb
        nb = run()
        assert nb["result"]["passed"] and nb["result"]["lines"][-1] == "The check holds."
        # n200: one row per check in krusgraph.health; parquet has no table history, so freshness says so (warn)
        health = [r.asDict() for r in spark.table("krusgraph.health").collect()]
        assert {r["run_id"] for r in health} == {"run-1"} and len(health) == len(nb["health"])
        assert {r["check"] for r in health} == {"key", "orphans", "join_rows", "join_sums", "row_count", "freshness", "quarantine"}
        assert {r["status"] for r in health if r["check"] == "freshness"} == {"warn"}
        assert {(r["check"], r["status"]) for r in health if r["check"] in ("key", "orphans", "join_rows", "join_sums")} == \
            {("key", "pass"), ("orphans", "pass"), ("join_rows", "pass"), ("join_sums", "pass")}
        assert run("run-2")["result"]["passed"]
        second = [r.asDict() for r in spark.table("krusgraph.health").filter("run_id = 'run-2'").collect()]
        assert all(r["baseline"] == r["count"] for r in second if r["check"] == "row_count")      # the same rows as run-1
        assert len(nb["result"]["keys"]) == 6 and len(nb["result"]["relationships"]) == 6
        assert all(k["holds"] for k in nb["result"]["keys"]) and all(r["holds"] for r in nb["result"]["relationships"])
        spark.sql("INSERT INTO gold.order_items SELECT * FROM gold.order_items LIMIT 1")      # the join repeated a row
        with pytest.raises(Exception, match="gold.order_items: .* rows after the join") as e:
            run()
        assert type(e.value).__name__ == "CheckFailed"
        # an orphan in silver and a gold sum that does not match its fact table
        spark.sql("DROP TABLE gold.order_items")
        items = next(v for v in g["views"] if v["fact"] == "order_items")
        spark.sql(f"SELECT * FROM ({gold.select_sql(items, g['silver_schema'])}) AS v").createOrReplaceTempView("items_v")
        # WB1 (F8): the other columns by name; SELECT * EXCEPT (...) parses only on Spark 4, and Fabric Runtime 1.3 is 3.5
        rest = "".join(f", `{c}`" for c in spark.table("items_v").columns if c not in ("order_id", "line_no", "product_id", "quantity"))
        spark.sql("SELECT order_id, line_no, product_id, quantity + CASE WHEN line_no = 1 THEN 1 ELSE 0 END AS quantity"
                  f"{rest} FROM items_v").write.format("parquet").saveAsTable("gold.order_items")
        spark.sql("INSERT INTO silver.order_items SELECT 4242, 1, product_id, 1.0 FROM silver.order_items LIMIT 1")
        with pytest.raises(Exception) as e:
            run()
        msg = str(e.value)
        assert type(e.value).__name__ == "CheckFailed" and msg.startswith("The check failed, so the pipeline stops: ")
        assert "order_items.order_id -> orders: 1 of " in msg and "(orphans)" in msg
        assert "gold.order_items: SUM(quantity) is " in msg
        failed = [r.asDict() for r in spark.table("krusgraph.health").filter("status = 'fail'").collect()]
        assert {r["check"] for r in failed} >= {"orphans", "join_sums"}                     # written before the run stopped
    finally:
        spark.stop()


def test_n200_the_pipeline_silver_notebook_stops_on_a_breaking_drift_in_pyspark(tmp_path):
    """n200: the pipeline's silver notebook starts with the drift step. On the shop as planned it records one pass row
    and goes on to write silver; with a new column it records a warning and goes on; with the key column of orders gone
    it stops before anything is written (no silver table, only the health rows)."""
    pytest.importorskip("pyspark")
    from fabric_backend import gold, health
    spark = _spark(tmp_path, "krusgraph-drift-test")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        for t, rows in seed_rows().items():
            spark.createDataFrame([tuple(r.values()) for r in rows], seed.SCHEMAS[t]).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        p = shop_plan(keys=GIVEN_KEYS)
        s = silver.spec(p, INFO, order_by={"orders": "order_date"})
        mark = {"plan_id": "plan-0123456789ab", "schema_fingerprint": "sha256:00"}
        cells = silver.cells(dict(s, drift=health.drift_spec(p, s, gold.spec(p, INFO), mark)))
        _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"; RUN_ID = "run-1"')
        drift = [r.asDict() for r in spark.table("krusgraph.health").collect()]
        assert [(r["check"], r["object"], r["status"]) for r in drift] == [("drift", "shop", "pass")]
        assert spark.catalog.tableExists("silver.orders")
        spark.sql("ALTER TABLE shop.orders ADD COLUMNS (coupon_code string)")
        _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"; RUN_ID = "run-2"')
        assert [(r["object"], r["rule"], r["status"]) for r in spark.table("krusgraph.health").filter("run_id = 'run-2'").collect()] == \
            [("shop.orders.coupon_code", "column_added", "warn")]
        spark.sql("DROP TABLE silver.orders")
        kept = spark.table("shop.orders").drop("order_id").collect()                        # the key column is gone
        schema = spark.table("shop.orders").drop("order_id").schema
        spark.sql("DROP TABLE shop.orders")
        spark.createDataFrame(kept, schema).write.format("parquet").saveAsTable("shop.orders")
        with pytest.raises(Exception) as e:
            _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"; RUN_ID = "run-3"')
        assert type(e.value).__name__ == "DriftBreaks" and "orders.order_id is gone" in str(e.value)
        assert not spark.catalog.tableExists("silver.orders")                              # nothing was written
        assert {r["status"] for r in spark.table("krusgraph.health").filter("run_id = 'run-3'").collect()} == {"fail", "warn"}
    finally:
        spark.stop()


def test_sap_demo_one_cell_notebook_writes_every_table(tmp_path):
    """fabric_backend/sap_demo.notebook_inline() as pasted into Fabric (round n33): every table written with its rows
    and types, leading zeros kept. Parquet instead of Delta, as in the tests above."""
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    from fabric_backend import sap_demo
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-sap-demo-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false").getOrCreate())
    try:
        cell = sap_demo.notebook_inline().replace('.format("delta")', '.format("parquet")')
        exec(compile(cell, "load_sap_demo_inline.py", "exec"), {"spark": spark})
        for name, (cols, kinds, rows) in sap_demo.tables().items():
            df = spark.table("sap_" + name.lower())
            assert df.columns == cols and df.count() == len(rows), name
        vbak = spark.table("sap_vbak")
        assert dict(vbak.dtypes)["NETWR"] == "decimal(15,2)" and dict(vbak.dtypes)["VBELN"] == "string"
        assert sorted(r.VBELN for r in vbak.collect()) == ["0000000001", "0000000001", "0000000002"]
    finally:
        spark.stop()


def test_n208_guessed_keys_keep_every_row_in_pyspark(tmp_path):
    """Round n208: the audit's two cases on a local Spark. `sales` (K4: customer_id + product_id + store_id) with the same
    customer buying the same product in the same store twice, and `invoice_lines` keyed by a bare `no` (K2) with line 1
    on two invoices: the generated notebook keeps every row, puts nothing in quarantine for a key, says so in its summary,
    and agrees with silver.simulate. The same customers loaded twice leave silver once the key is given (K1)."""
    from fabric_backend.schema import Column, Schema, Table
    from silver_cases import N208_TABLES as TABLES, n208_rows as rows
    spark = _spark(tmp_path, "krusgraph-n208-test")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS dbo")
        ddl = {"int": "int", "varchar": "string", "decimal(18,2)": "double"}
        data = rows()
        data["customers"].append({"customer_id": 1, "name": "Ada"})                        # a real duplicate, for the K1 run
        for t, rs in data.items():
            spark.createDataFrame([tuple(r[c] for c, _ in TABLES[t]) for r in rs],
                                  ", ".join(f"{c} {ddl[ty]}" for c, ty in TABLES[t])).write.format("parquet").mode("overwrite").saveAsTable(f"dbo.{t}")
        sch = Schema(schema="dbo")
        for t, cols in TABLES.items():
            sch.tables[t] = Table(t, [Column(c, ty) for c, ty in cols], schema="dbo")
        info = dict(INFO, schema="dbo")
        for keys, silver_schema in ((None, "silver"), ({"customers": ["customer_id"]}, "silver_k1")):
            s = silver.spec(plan(sch, keys), info, silver_schema=silver_schema)
            ns = _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
            expected = silver.simulate(s, data)
            for t in data:
                assert spark.read.table(f"{silver_schema}.{t}").count() == len(expected["silver"][t]), (keys, t)
            assert spark.read.table(f"{silver_schema}.sales").count() == 3 and spark.read.table(f"{silver_schema}.invoice_lines").count() == 3
            assert ns["summary"]["sales"]["duplicates"] == ("none removed: the key (customer_id, product_id, store_id) was not checked, "
                                                            "so every row was kept")
            q = spark.read.table(f"{silver_schema}.krusgraph_quarantine")
            got = sorted((r["source_table"], r["rule"]) for r in q.collect())
            assert got == sorted((x["source_table"], x["rule"]) for x in expected["quarantine"])
            if keys:
                assert got == [("customers", "K1")] and spark.read.table(f"{silver_schema}.customers").count() == 2
                assert "duplicates" not in ns["summary"]["customers"]
            else:
                assert got == [] and spark.read.table(f"{silver_schema}.customers").count() == 3
    finally:
        spark.stop()


def test_ap2_blank_sap_partners_stay_in_silver_and_the_real_orphan_is_quarantined_in_pyspark(tmp_path):
    """AP2: the bug of the live run of 18 Nov 2026 on a local Spark. The SAP demo's sap_vbpa has partner rows whose KUNNR
    or PARNR is blank (a contact person has no customer number, a customer partner no contact number); the silver
    notebook keeps them, as validate_plan counts them, plus one row with zeros only (the pack marks VBPA -> KNA1
    optional). Only the item of order 0000000009, which has no header, goes to quarantine; and the pipeline's check
    notebook, run on the silver tables with spark.sql, finds no orphan in sap_vbpa."""
    pytest.importorskip("pyspark")
    from pyspark.sql.types import DecimalType, StringType, StructField, StructType
    from decimal import Decimal
    from fabric_backend import pipeline, sap_demo
    spark = _spark(tmp_path, "krusgraph-ap2-blank-partner")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS sap")
        tables = sap_demo.tables()
        cols, kinds, rows = tables["VBPA"]
        tables["VBPA"] = (cols, kinds, list(rows) + [("100", "0000000002", "000000", "AG", "0000000000", "", "")])
        for name, (cols, kinds, rows) in tables.items():
            schema = StructType([StructField(c, DecimalType(15, 2) if k != "string" else StringType(), True) for c, k in zip(cols, kinds)])
            data = [tuple(Decimal(str(v)) if k != "string" and v is not None else v for v, k in zip(r, kinds)) for r in rows]
            spark.createDataFrame(data, schema).write.format("parquet").saveAsTable(f"sap.sap_{name.lower()}")
        sch, _ = sap_demo.sqlite(schema="sap")
        p = plan(sch)
        s = silver.spec(p, dict(INFO, schema="sap", item_name="demo_lh"), silver_schema="sap_silver")
        _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
        q = spark.read.table("sap_silver.krusgraph_quarantine")
        got = sorted((r["source_table"], json.loads(r["row_json"]).get("VBELN")) for r in q.collect())
        assert got == [("sap_vbap", "0000000009")], got
        assert spark.read.table("sap_silver.sap_vbpa").count() == len(tables["VBPA"][2]) == 6
        rels = [r for r in pipeline.check_spec(p, s, {"gold_schema": "gold", "views": []})["relationships"] if r["source"] == "sap_vbpa"]

        def execute(sql):
            return [r.asDict() for r in spark.sql(sql).collect()]
        for r in rels:
            out = pipeline._CHECK["check_reference"](execute, "sap_silver", r)
            assert out["holds"] and out["orphans"] == 0, out
    finally:
        spark.stop()


def test_ap2_demo36_notebook_and_the_three_analysis_notebooks_run_in_pyspark(tmp_path, capsys):
    """AP2: the 36-month synthetic SAP demo notebook writes nothing on its default dry run, refuses dbo, then writes the
    17 tables in its own schema; on those tables the notebooks for A7, A8 and A3 run every cell, pass the data check
    against analysis_plan's counts and write their one marked table each. MLflow, statsmodels, FLAML and scikit-learn
    are not installed here, so each says it was skipped (never silently); Fabric's runtime has them."""
    pytest.importorskip("pyspark")
    from fabric_backend import analysis_notebook, analysis_plan, sap_demo36
    spark = _spark(tmp_path, "krusgraph-ap2-analysis")
    try:
        cells = sap_demo36.notebook_cells(target_schema="sap")
        _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"')                       # DRY_RUN = True: nothing written
        assert not spark.catalog.tableExists("sap.sap_vbrk")
        with pytest.raises(ValueError, match="is refused"):
            _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"; DRY_RUN = False; TARGET_SCHEMA = "dbo"')
        _run_cells(spark, cells, 'TABLE_FORMAT = "parquet"; DRY_RUN = False')
        assert spark.read.table("sap.sap_vbrp").count() == len(sap_demo36.tables()["VBRP"][2])
        s, execute = sap_demo36.sqlite()
        result = analysis_plan.recommend(plan(s), execute)
        info = dict(workspace_id="w", item_id="lh-1", item_name="demo_lh", schema="sap", schemas_enabled=True)
        expected = {"A7": None, "A8": 293, "A3": 492}
        capsys.readouterr()
        for a in analysis_notebook.ANALYSES:
            _run_cells(spark, analysis_notebook.cells(analysis_notebook.spec(result, a, info)), 'TABLE_FORMAT = "parquet"')
            out = spark.read.table(f"krusgraph_analysis.{analysis_notebook.OUTPUT[a]}")
            if expected[a] is not None:
                assert out.count() == expected[a], a
            printed = capsys.readouterr().out
            assert "MLflow is not installed here" in printed and "differs" not in printed, a
            skipped = {"A7": "FLAML (AutoML) is not installed here", "A8": "scikit-learn is not installed here", "A3": "not logged (no MLflow)"}
            if a == "A8" and _installed("sklearn"):                                  # ANALYS1: where it is installed, k-means runs
                skipped[a] = "k-means: k = "
            assert skipped[a] in printed, a
        forecast = spark.read.table("krusgraph_analysis.forecast_monthly")
        assert {r["kind"] for r in forecast.collect()} == {"backtest", "forecast"}
        classes = {r["abc"] for r in spark.read.table("krusgraph_analysis.abc_xyz").collect()}
        assert classes == {"A", "B", "C"}
        # a second run replaces only its own marked table; a foreign table of that name stops the notebook
        spark.sql("CREATE SCHEMA IF NOT EXISTS other")
        spark.createDataFrame([(1,)], "x int").write.format("parquet").saveAsTable("other.rfm_segments")
        with pytest.raises(ValueError, match="was not written by this notebook"):
            _run_cells(spark, analysis_notebook.cells(analysis_notebook.spec(result, "A8", info, output_schema="other")),
                       'TABLE_FORMAT = "parquet"')
        # ANALYS1: the customers come in the same order on every run (k-means and the quintiles' ties depend on it)
        quiet = 'TABLE_FORMAT = "parquet"; WRITE_OUTPUT = False'
        ns = _run_cells(spark, analysis_notebook.cells(analysis_notebook.spec(result, "A8", info)), quiet)
        assert list(ns["result_df"]["customer"]) == sorted(ns["result_df"]["customer"])
        # ANALYS1: a month the data only partly covers is left out of the forecast, and a line says so
        capsys.readouterr()
        ns = _run_cells(spark, analysis_notebook.cells(analysis_notebook.spec(result, "A7", info)), quiet + '; DATE_TO = "2026-10-14"')
        assert "2026-10 is left out: the data ends on 2026-10-14" in capsys.readouterr().out
        months = list(ns["result_df"]["month"])
        assert "2026-10" in months[-ns["h"]:] and months[ns["h"] - 1] == "2026-09"         # held out to September; October is forecast
        # ANALYS1: a header row that is there twice would double its items' amounts: the notebook stops before it reads
        once = spark.read.table("sap.sap_vbrk")
        once.union(once.limit(3)).write.format("parquet").saveAsTable("sap.sap_vbrk_twice")
        spark.sql("DROP TABLE sap.sap_vbrk")
        spark.sql("ALTER TABLE sap.sap_vbrk_twice RENAME TO sap.sap_vbrk")
        for a in ("A7", "A8"):
            with pytest.raises(ValueError, match=r"3 document\(s\) are in sap_vbrk more than once \(MANDT \+ VBELN\).*doubled"):
                _run_cells(spark, analysis_notebook.cells(analysis_notebook.spec(result, a, info)), quiet)
    finally:
        spark.stop()


# ------------------------------------------------------------------ ANALYS1: whole weeks, empty weeks, too few rows ------
# The forecast's own functions (advanced_stages.CORE) where they need only pandas, so this job runs them. The checks that
# need scikit-learn (the backtest, the groups) are in tests/test_aa1_advanced_stages.py.

@pytest.fixture(scope="module")
def forecast_core():
    from fabric_backend import advanced_stages
    pytest.importorskip("pandas")
    ns: dict = {}
    exec(advanced_stages.CORE, ns)                                                     # noqa: S102
    return ns


@pytest.fixture(scope="module")
def sap_orders():
    """The sales order headers (VBAK) of the 36-month SAP demo: 4,267 rows, ERDAT as SAP writes a date."""
    import pandas as pd
    from fabric_backend import sap_demo36
    cols, _kinds, rows = sap_demo36.tables()["VBAK"]
    return pd.DataFrame(rows, columns=cols)


def _order_days(dates):
    import pandas as pd
    return pd.DataFrame({"order_id": range(len(dates)), "order_date": pd.to_datetime(dates)})


def test_a_week_without_orders_is_zero_not_missing(forecast_core):
    # Mondays over five weeks, none in the third
    weekly = forecast_core["weekly_orders"](_order_days(["2026-03-02", "2026-03-09", "2026-03-23", "2026-03-30", "2026-03-30"]), "order_date")
    assert list(weekly) == [1.0, 1.0, 0.0, 1.0, 2.0] and str(weekly.index[2].date()) == "2026-03-16"


def test_a_week_the_data_only_half_covers_is_left_out(forecast_core, sap_orders, capsys):
    """The data has orders on every weekday. Cut on a Tuesday, the last week would hold two days of orders and be read as
    a week of few orders: by the backtest, and a year later by the baseline."""
    import pandas as pd
    dates = forecast_core["as_dates"](sap_orders["ERDAT"])
    assert set(dates.dt.weekday) == set(range(7))
    whole = forecast_core["weekly_orders"](sap_orders, "ERDAT")
    cut = sap_orders[dates <= pd.Timestamp("2026-10-20")]                               # a Tuesday
    capsys.readouterr()
    weekly = forecast_core["weekly_orders"](cut, "ERDAT")
    said = capsys.readouterr().out
    assert str(weekly.index[-1].date()) == "2026-10-12"                                 # the week of 19 October is left out
    assert weekly.iloc[-1] == whole.loc["2026-10-12"]
    assert "The week that starts 2026-10-19 is left out: the data ends on 2026-10-20 (Tuesday)" in said
    # the first week: the data starts on a Wednesday (1 November 2023), so the week of 30 October 2023 is left out too
    assert str(dates.min().date()) == "2023-11-01" and str(weekly.index[0].date()) == "2023-11-06"
    assert "The week that starts 2023-10-30 is left out: the data starts on 2023-11-01 (Wednesday)" in said


def test_a_week_is_whole_when_the_data_ends_on_the_last_weekday_there_are_orders_on(forecast_core, capsys):
    """Orders on Mondays to Fridays only: data that ends on a Friday ends a whole week."""
    import pandas as pd
    days = pd.bdate_range("2026-01-05", "2026-03-27")                                   # Monday ... Friday
    weekly = forecast_core["weekly_orders"](_order_days(days), "order_date")
    assert len(weekly) == 12 and set(weekly) == {5.0} and "left out" not in capsys.readouterr().out
    weekly = forecast_core["weekly_orders"](_order_days(days[:-1]), "order_date")       # ends on a Thursday
    assert len(weekly) == 11 and set(weekly) == {5.0}


def test_a_stray_date_stops_the_forecast_with_a_reason(forecast_core, sap_orders):
    """One order dated 1 January 1900 would stretch the series over 6,600 weeks, nearly all of them 0."""
    from fabric_backend import advanced_stages
    stray = sap_orders.copy()
    stray.loc[stray.index[0], "ERDAT"] = "19000101"
    ok, why = forecast_core["steady"](forecast_core["weekly_orders"](stray, "ERDAT"))
    assert not ok and "weeks from 1900-01-01 to" in why and "have no orders" in why and "Nothing was trained" in why
    assert forecast_core["steady"](forecast_core["weekly_orders"](sap_orders, "ERDAT")) == (True, "")
    train = advanced_stages.TRAIN["forecast"]                                           # and the notebook asks before it fits
    assert train.index("ok, why = steady(weekly)") < train.index("bt = backtest(weekly")


def test_too_few_rows_weeks_or_customers_are_refused_with_the_number(forecast_core):
    from fabric_backend import advanced_stages as A
    P = {"min_orders": A.MIN_ORDERS, "min_weeks": A.MIN_WEEKS, "min_customers": A.MIN_CUSTOMERS}
    assert forecast_core["enough"](60, P) == (False, A.TOO_FEW.format(n=60, min=A.MIN_ORDERS))
    assert forecast_core["enough"](250, P, n_weeks=12) == (False, "Too few weeks for a forecast (12; it starts at 30). The feature table is still useful.")
    assert forecast_core["enough"](250, P, n_customers=12)[1].startswith("Too few customers for segments (12; they start at 30)")
    assert forecast_core["enough"](250, P, n_weeks=30, n_customers=30) == (True, "")


def test_wb1_sap_gold_keeps_one_row_per_silver_row_in_pyspark(tmp_path):
    """WB1 (F8 in docs/WORKLOAD-TEST-2026-11-17.md): the SAP path on a local Spark, on both CI lines (PySpark 3.5, the
    Spark of Fabric Runtime 1.3, and 4.0). The synthetic SAP demo goes through the generated silver notebook into
    sap_silver and the gold views' SELECTs into sap_gold; every gold view, sap_vbrp, sap_lips, sap_vbap, sap_vbpa and
    sap_vbrk among them, has exactly the rows and sums of its silver fact table, and the generated check notebook says
    so for each of them and passes."""
    pytest.importorskip("pyspark")
    from fabric_backend import gold, notebook, pipeline, sap_demo
    spark = _spark(tmp_path, "krusgraph-wb1-sap-gold")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS sap")
        spark.catalog.setCurrentDatabase("sap")
        exec(compile(sap_demo.notebook_inline().replace('.format("delta")', '.format("parquet")'), "load_sap_demo.py", "exec"),
             {"spark": spark})
        spark.catalog.setCurrentDatabase("default")
        p = plan(sap_demo.sqlite()[0])
        info = dict(INFO, item_name="demo_lh", schema="sap")
        s = silver.spec(p, info, silver_schema="sap_silver")
        _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
        g = gold.spec(p, info, silver_schema="sap_silver", gold_schema="sap_gold")
        names = {v["name"] for v in g["views"]}
        assert {"sap_gold.sap_vbrp", "sap_gold.sap_lips", "sap_gold.sap_vbap", "sap_gold.sap_vbpa", "sap_gold.sap_vbrk"} <= names
        spark.sql("CREATE SCHEMA IF NOT EXISTS sap_gold")
        for v in g["views"]:
            spark.sql(f"SELECT * FROM ({gold.select_sql(v, g['silver_schema'])}) AS v WHERE "
                      + (" AND ".join(f"({c['check']})" for c in v["constraints"]) or "1 = 1")).write.format("parquet").saveAsTable(v["name"])
            assert spark.table(v["name"]).count() == spark.table(f"sap_silver.{v['fact']}").count() > 0, v["name"]
        text = pipeline.check_source(pipeline.check_spec(p, s, g), "demo_lh.sap")
        nb = _run_cells(spark, notebook.parse(text), 'SILVER_SCHEMA = "sap_silver"; GOLD_SCHEMA = "sap_gold"; '
                                                     'TABLE_FORMAT = "parquet"; RUN_ID = "run-1"')
        assert nb["result"]["passed"], nb["result"]["lines"]
        views = {v["view"]: v for v in nb["result"]["joins"]}
        assert set(views) == names
        assert all(v["rows_before"] == v["rows_after"] > 0 and all(x["holds"] for x in v["sums"]) for v in views.values())
    finally:
        spark.stop()


def test_sr3_sap_flow_view_runs_in_pyspark_with_one_row_per_order_item(tmp_path):
    """SR3: the gold view of the SAP process flow (gold.spec's sap_flow, sap_flow.view) runs as a Spark SELECT over the
    silver tables of the synthetic SAP demo, on both CI lines, with one row per order item (VBAP) and 0/1 flags."""
    pytest.importorskip("pyspark")
    from fabric_backend import gold, sap_demo
    spark = _spark(tmp_path, "krusgraph-sr3-sap-flow")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS sap")
        spark.catalog.setCurrentDatabase("sap")
        exec(compile(sap_demo.notebook_inline().replace('.format("delta")', '.format("parquet")'), "load_sap_demo.py", "exec"),
             {"spark": spark})
        spark.catalog.setCurrentDatabase("default")
        p = plan(sap_demo.sqlite()[0])
        info = dict(INFO, item_name="demo_lh", schema="sap")
        s = silver.spec(p, info, silver_schema="sap_silver")
        _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
        g = gold.spec(p, info, silver_schema="sap_silver", gold_schema="sap_gold")
        rows = spark.sql(g["sap_flow"]["select"]).collect()
        assert len(rows) == spark.table("sap_silver.sap_vbap").count() > 0
        assert len({(r["MANDT"], r["VBELN"], r["POSNR"]) for r in rows}) == len(rows)
        assert all(r["has_delivery"] in (0, 1) and r["has_invoice"] in (0, 1) for r in rows)
    finally:
        spark.stop()


def test_lfd3_the_change_lists_filter_runs_in_pyspark_as_simulated_and_gold_carries_the_region(tmp_path):
    """LFD3: scenario A on shop_lfd. The silver notebook with filter_rows (test customers, with a cascade) leaves LFD1's
    numbers in silver, agrees with silver.simulate table by table and in the quarantine, and leaves the source as it was;
    with a cascade that leaves out addresses, the addresses keep every row. The gold view of orders, with add_column
    region, has one row per silver order."""
    pytest.importorskip("pyspark")
    from fabric_backend import changes, gold, lfd_demo
    spark = _spark(tmp_path, "krusgraph-lfd3-test")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        rows = lfd_demo.shop_rows()
        for t, ddl in lfd_demo.SHOP_SCHEMAS.items():
            spark.createDataFrame(rows[t], ddl).write.format("parquet").mode("overwrite").saveAsTable(f"shop.{t}")
        data = {t: [dict(zip([c.split()[0] for c in ddl.split(", ")], r)) for r in rows[t]] for t, ddl in lfd_demo.SHOP_SCHEMAS.items()}
        p = plan(lfd_demo._shop_schema("shop"), None, [{"source": "orders", "source_cols": ["ship_to_id"], "target": "addresses",
                                                        "target_cols": ["address_id"]}])
        c1 = {"type": "filter_rows", "table": "customers", "drop_where": {"column": "is_test", "op": "is_true"},
              "cascade": ["addresses", "audit_log", "order_items", "orders"]}
        c2 = {"type": "add_column", "table": "orders", "from": "addresses", "columns": ["region"]}
        before = {t: spark.read.table(f"shop.{t}").count() for t in data}
        for cascade, silver_schema in ((c1["cascade"], "silver"), (["order_items", "orders"], "silver_part")):
            applied = changes.apply([{**c1, "cascade": cascade}, c2], p)
            assert applied["result"] == "ok", applied
            s = silver.spec(p, INFO, silver_schema=silver_schema, changes=applied)
            _run_cells(spark, silver.cells(s), f'TABLE_FORMAT = "parquet"; SILVER_SCHEMA = "{silver_schema}"')
            expected = silver.simulate(s, data)
            for t in data:
                assert spark.read.table(f"{silver_schema}.{t}").count() == len(expected["silver"][t]), (silver_schema, t)
            q = spark.read.table(f"{silver_schema}.krusgraph_quarantine")
            got = {(r["source_table"], r["rule"], r["reason"]): r["count"] for r in q.groupBy("source_table", "rule", "reason").count().collect()}
            want: dict = {}
            for x in expected["quarantine"]:
                want[(x["source_table"], x["rule"], x["reason"])] = want.get((x["source_table"], x["rule"], x["reason"]), 0) + 1
            assert got == want
            assert {t: spark.read.table(f"shop.{t}").count() for t in data} == before                    # the source is unchanged
        assert [spark.read.table(f"silver.{t}").count() for t in ("customers", "addresses", "orders", "order_items")] == [10, 17, 60, 134]
        assert [spark.read.table(f"silver_part.{t}").count() for t in ("customers", "addresses", "orders", "order_items")] == [10, 19, 60, 134]
        g = gold.spec(p, INFO, changes=changes.apply([c1, c2], p))
        view = next(v for v in g["views"] if v["fact"] == "orders")
        got = gold.run_select(view, g, lambda sql: [r.asDict() for r in spark.sql(sql).collect()])
        assert len(got) == 60 == len({r["order_id"] for r in got}) and {r["addresses_region"] for r in got} == {"North", "South"}
    finally:
        spark.stop()


def test_tb3_tilde_names_give_the_same_silver_and_gold_in_pyspark(tmp_path):
    """TB3: the synthetic SAP demo with every column named TABLE~FIELD (`VBAK~VBELN`, as `sap-demo mirror --tilde-names`
    writes them) goes through the generated silver notebook and the gold views' SELECTs like the plain names do: the
    same row counts in silver, the quarantine and gold, the combined key columns written without a tilde, and every gold
    view's columns named FIELD. Synthetic data only."""
    pytest.importorskip("pyspark")
    from fabric_backend import gold, sap_demo
    spark = _spark(tmp_path, "krusgraph-tb3-tilde")
    try:
        counts = {}
        for tilde, src in ((False, "sap"), (True, "sapt")):
            spark.sql(f"CREATE SCHEMA IF NOT EXISTS {src}")
            from pyspark.sql.types import DecimalType, StringType, StructField, StructType
            from decimal import Decimal
            for name, (cols, kinds, rows) in sap_demo.tables().items():
                fields = [StructField(f"{name}~{c}" if tilde else c, DecimalType(15, 2) if k != "string" else StringType(), True)
                          for c, k in zip(cols, kinds)]
                data = [tuple(Decimal(str(v)) if k != "string" else v for v, k in zip(r, kinds)) for r in rows]
                spark.createDataFrame(data, StructType(fields)).write.format("parquet").saveAsTable(f"{src}.sap_{name.lower()}")
            p = plan(sap_demo.sqlite(schema=src, tilde=tilde)[0])
            info = dict(INFO, item_name="demo_lh", schema=src)
            s = silver.spec(p, info, silver_schema=f"{src}_silver")
            _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
            g = gold.spec(p, info, silver_schema=f"{src}_silver", gold_schema=f"{src}_gold")
            got = {t: spark.table(f"{src}_silver.{t}").count() for t in sorted(x.name for x in p.schema)}
            got["quarantine"] = spark.table(f"{src}_silver.krusgraph_quarantine").count()
            combined = {t: sorted(c for c in spark.table(f"{src}_silver.{t}").columns if c.endswith("_key")) for t in got if t != "quarantine"}
            for v in g["views"]:
                df = spark.sql(f"SELECT * FROM ({gold.select_sql(v, g['silver_schema'])}) AS v WHERE "
                               + (" AND ".join(f"({c['check']})" for c in v["constraints"]) or "1 = 1"))
                got[v["fact"]] = (got[v["fact"]], df.count(), df.columns)
            counts[tilde] = (got, combined)
        assert counts[True] == counts[False]
        assert counts[True][0]["quarantine"] == 1 and counts[True][1]["sap_vbak"] == ["MANDT_KUNNR_key", "MANDT_VBELN_key", "MANDT_VKORG_key"]
    finally:
        spark.stop()


def test_bin2_image_columns_run_in_pyspark(tmp_path, monkeypatch):
    """BIN2 (KRUSGRAPH_BIN2=1): the gold views' image columns run for real on a local Spark, on a dimension view and on the
    fact view that carries the photo, and agree value for value with image_columns.data_uri: a JPEG, a PNG, a GIF and a BMP
    become data URIs, a WEBP and anything else, an empty value, NULL and a picture above the limit become NULL."""
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession
    from fabric_backend import gold, image_columns
    from fabric_backend.schema import Schema
    monkeypatch.setenv("KRUSGRAPH_BIN2", "1")
    photos = [b"\xff\xd8\xff\xe0" + bytes(range(256)) * 4, b"\x89PNG\r\n\x1a\n" + b"p" * 300, b"GIF89a" + b"g" * 10,
              b"BM" + b"\x00" * 50, b"RIFF\x00\x00\x00\x00WEBPVP8 ", b"RIFF\x00\x00\x00\x00WAVEfmt ", b"%PDF-1.7", b"", None,
              b"\xff\xd8\xff" + b"j" * 24000]
    rows = [("dbo", "stock_item", "stock_item_id", "int", 1), ("dbo", "stock_item", "name", "varchar", 2),
            ("dbo", "stock_item", "photo", "varbinary(max)", 3),
            ("dbo", "sale", "sale_id", "int", 1), ("dbo", "sale", "stock_item_id", "int", 2), ("dbo", "sale", "quantity", "int", 3)]
    p = plan(Schema.from_information_schema(rows), {"stock_item": ["stock_item_id"], "sale": ["sale_id"]})
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-bin2-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "2").getOrCreate())
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS silver")
        spark.createDataFrame([(i, f"item {i}", ph) for i, ph in enumerate(photos)], "stock_item_id int, name string, photo binary") \
            .write.format("parquet").mode("overwrite").saveAsTable("silver.stock_item")
        spark.createDataFrame([(100 + i, i, 1) for i in range(len(photos))], "sale_id int, stock_item_id int, quantity int") \
            .write.format("parquet").mode("overwrite").saveAsTable("silver.sale")
        g = gold.spec(p, {**INFO, "schema": "dbo"}, dimensions=True)
        assert {c["image"] for c in g["image_columns"]["columns"]} == {"photo_image", "stock_item_photo_image"}

        def execute(sql):
            return [r.asDict() for r in spark.sql(sql).collect()]
        expected = [image_columns.data_uri(ph) for ph in photos]
        assert [e is not None for e in expected] == [True] * 4 + [False] * 6          # BIN2b: the WEBP (5th) is NULL too
        for v in gold.all_views(g):
            got = gold.run_select(v, g, execute)
            img = v["images"][0]["as"]
            key = "stock_item_id"
            assert sorted(((r[key], r[img]) for r in got), key=lambda x: x[0]) == list(enumerate(expected)), v["name"]
    finally:
        spark.stop()


def test_guid1_silver_reads_binary_uniqueidentifier_columns_as_text_in_pyspark(tmp_path, monkeypatch):
    """GUID1 (KRUSGRAPH_GUID1=1): a warehouse keeps a uniqueidentifier as 16 bytes in Delta. The silver notebook reads each
    such column as its 36-character text in SQL Server's byte order (uuid.bytes_le), so the silver tables hold strings,
    the reference from orders to customers still matches, and the orphan goes to quarantine. A column that is already
    text is left as it is."""
    pytest.importorskip("pyspark")
    import uuid
    from fabric_backend.schema import Schema
    monkeypatch.setenv("KRUSGRAPH_GUID1", "1")
    rows = [("shop", "customers", "customer_id", "uniqueidentifier", 1), ("shop", "customers", "name", "varchar", 2),
            ("shop", "orders", "order_id", "int", 1), ("shop", "orders", "customer_id", "uniqueidentifier", 2),
            ("shop", "notes", "note_id", "uniqueidentifier", 1), ("shop", "notes", "body", "varchar", 2)]
    p = plan(Schema.from_information_schema(rows, schema="shop"), {"customers": ["customer_id"], "orders": ["order_id"], "notes": ["note_id"]})
    ids = [uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff"), uuid.UUID("0e984725-c51c-4bf4-9960-e1c80e27aba0")]
    orphan = uuid.UUID("11111111-2222-3333-4444-555555555555")
    spark = _spark(tmp_path, "krusgraph-guid1-test")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS shop")
        spark.createDataFrame([(bytearray(u.bytes_le), f"c{i}") for i, u in enumerate(ids)], "customer_id binary, name string") \
            .write.format("parquet").mode("overwrite").saveAsTable("shop.customers")
        spark.createDataFrame([(1, bytearray(ids[0].bytes_le)), (2, bytearray(ids[1].bytes_le)), (3, bytearray(orphan.bytes_le)), (4, None)],
                              "order_id int, customer_id binary").write.format("parquet").mode("overwrite").saveAsTable("shop.orders")
        spark.createDataFrame([(str(ids[0]), "already text")], "note_id string, body string") \
            .write.format("parquet").mode("overwrite").saveAsTable("shop.notes")
        s = silver.spec(p, INFO)
        assert "guid_columns" in s
        _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
        cust = spark.read.table("silver.customers")
        assert dict(cust.dtypes)["customer_id"] == "string"
        assert sorted(r["customer_id"] for r in cust.collect()) == sorted(str(u) for u in ids)
        orders = {r["order_id"]: r["customer_id"] for r in spark.read.table("silver.orders").collect()}
        assert orders == {1: str(ids[0]), 2: str(ids[1]), 4: None}             # 3 points at no customer: quarantined
        q = spark.read.table("silver.krusgraph_quarantine").filter("source_table = 'orders'").collect()
        assert len(q) == 1 and json.loads(q[0]["row_json"])["customer_id"] == str(orphan)
        assert [r["note_id"] for r in spark.read.table("silver.notes").collect()] == [str(ids[0])]
    finally:
        spark.stop()


def test_goldsum1_kept_rows_and_signed_totals_run_in_pyspark(tmp_path, monkeypatch):
    """GOLDSUM1 (KRUSGRAPH_TRUE_TOTALS=1): the second example company's SAP and Dynamics 365 rows through the generated silver
    notebook, the gold views' SELECTs and the generated check notebook. The bill without an accounting document stays and is
    noted, the billed and won totals are the known ones, and the check passes with the kept rows."""
    pytest.importorskip("pyspark")
    from fabric_backend import gold, notebook, pipeline
    from fabric_backend.schema import Schema
    from fixtures import second_company as Z
    monkeypatch.setenv("KRUSGRAPH_TRUE_TOTALS", "1")
    spark = _spark(tmp_path, "krusgraph-goldsum1")
    try:
        for sc in ("sap", "crm"):
            tables = Z.data((sc,))[sc]
            schema = Schema.from_information_schema([(sc, t, c, k, i) for t, (cols, kinds, _) in tables.items()
                                                     for i, (c, k) in enumerate(zip(cols, kinds), 1)], schema=sc)
            spark.sql(f"CREATE SCHEMA IF NOT EXISTS {sc}")
            for t, (cols, kinds, rows) in tables.items():
                spark.createDataFrame([tuple(r) for r in rows], ", ".join(f"`{c}` {k}" for c, k in zip(cols, kinds))) \
                    .write.format("parquet").mode("overwrite").saveAsTable(f"{sc}.{t}")
            p = plan(schema)
            info = dict(INFO, item_name="zulu_lh", schema=sc)
            s = silver.spec(p, info, silver_schema=f"{sc}_silver")
            _run_cells(spark, silver.cells(s), 'TABLE_FORMAT = "parquet"')
            g = gold.spec(p, info, silver_schema=f"{sc}_silver", gold_schema=f"{sc}_gold")
            spark.sql(f"CREATE SCHEMA IF NOT EXISTS {sc}_gold")
            for v in g["views"]:
                spark.sql(f"SELECT * FROM ({gold.select_sql(v, g['silver_schema'])}) AS v WHERE "
                          + (" AND ".join(f"({c['check']})" for c in v["constraints"]) or "1 = 1")).write.format("parquet").saveAsTable(v["name"])
            for v in g["true_totals"]["views"]:
                for sql in v["counts"].values():
                    spark.sql(sql).collect()
            nb = _run_cells(spark, notebook.parse(pipeline.check_source(pipeline.check_spec(p, s, g), f"zulu_lh.{sc}")),
                            f'SILVER_SCHEMA = "{sc}_silver"; GOLD_SCHEMA = "{sc}_gold"; TABLE_FORMAT = "parquet"; RUN_ID = "{sc}-1"')
            assert nb["result"]["passed"], nb["result"]["lines"]
        truth = Z.truth()
        billed = spark.sql("SELECT BUKRS, WAERK, SUM(NETWR_signed) AS total FROM sap_gold.vbrk GROUP BY BUKRS, WAERK").collect()
        assert {(r["BUKRS"], r["WAERK"]): r["total"] for r in billed} == truth["invoiced"]
        won = spark.sql("SELECT transactioncurrency_isocurrencycode AS iso, SUM(actualvalue) AS total FROM crm_gold.opportunity "
                        "WHERE statecode = 1 GROUP BY transactioncurrency_isocurrencycode").collect()
        assert {r["iso"]: r["total"] for r in won} == truth["won"]
        noted = spark.table("sap_silver.krusgraph_quarantine").filter("source_table = 'VBRK'").collect()
        assert len(noted) == 1 and noted[0]["reason"].endswith("kept in silver as it is")
        status = {r["status"] for r in spark.table("krusgraph.health").filter("run_id = 'sap-1' AND `check` = 'orphans'").collect()}
        assert status == {"pass", "warn"}
    finally:
        spark.stop()


def _written_out(df) -> int:
    """The characters of every expression in Spark's optimised plan: what the planner holds, whatever the number of rows."""
    size, left = 0, [df._jdf.queryExecution().optimizedPlan()]
    while left:
        node = left.pop()
        parts, below = node.expressions(), node.children()
        size += sum(len(parts.apply(i).toString()) for i in range(parts.size()))
        left += [below.apply(i) for i in range(below.size())]
    return size


def test_draftsum1_the_shared_rows_and_the_payment_sql_run_in_pyspark(tmp_path, monkeypatch):
    """DRAFTSUM1: the SELECT that the Databricks, dbt, view and shared customer drafts read a table through (KRUSGRAPH_TRUE_TOTALS)
    gives the second example company's known totals, and a payment that a BgMax and a camt.054 file both give is one payment in the
    drafted gold view and none of the listed doubts."""
    pytest.importorskip("pyspark")
    from decimal import Decimal
    from fabric_backend import bank_parse, draft_totals, payment_refs
    from fabric_backend.dialects import DATABRICKS as spark_sql
    from fabric_backend.schema import Schema
    from fixtures import second_company as Z
    monkeypatch.setenv("KRUSGRAPH_TRUE_TOTALS", "1")
    spark = _spark(tmp_path, "krusgraph-draftsum1")
    try:
        total = {}
        for sc, asked in (("sap", {"VBRK": "NETWR_signed", "VBRP": "NETWR_signed", "VBAP": "NETWR"}), ("crm", {"opportunity": "actualvalue"}),
                          ("portal", {"Bestellungen": "Betrag"})):
            tables = Z.data((sc,))[sc]
            schema = Schema.from_information_schema([(sc, t, c, k, i) for t, (cols, kinds, _) in tables.items()
                                                     for i, (c, k) in enumerate(zip(cols, kinds), 1)], schema=sc)
            spark.sql(f"CREATE SCHEMA IF NOT EXISTS {sc}")
            for t, (cols, kinds, rows) in tables.items():
                typed = {"bit": bool, "date": lambda v: datetime.date.fromisoformat(str(v))}
                spark.createDataFrame([tuple(typed[k](v) if k in typed and v is not None else v for v, k in zip(r, kinds)) for r in rows],
                                      ", ".join(f"`{c}` {'boolean' if k == 'bit' else k}" for c, k in zip(cols, kinds))) \
                    .write.format("parquet").mode("overwrite").saveAsTable(f"{sc}.{t}")
            p = plan(schema)
            for t, c in asked.items():
                sql = draft_totals.source_sql(p, t, lambda x, sc=sc: spark_sql.table(sc, x), spark_sql.quote)["sql"]
                only = " WHERE statecode = 1" if t == "opportunity" else ""
                total[t] = spark.sql(f"SELECT SUM({c}) AS total FROM ({sql}) AS v{only}").collect()[0]["total"]
        truth = {k: sum(v.values()) for k, v in Z.truth().items() if isinstance(v, dict)}
        assert total == {"VBRK": truth["invoiced"], "VBRP": truth["invoiced"], "VBAP": truth["ordered"], "opportunity": truth["won"],
                         "Bestellungen": truth["portal_ordered"]}

        rows = {t: [] for t in bank_parse.TABLES}
        for sid, kind in (("bg", "bgmax"), ("n", "camt.054")):
            of = {"STATEMENT_ID": sid, "ENTRY_NO": 1, "TX_NO": 1, "CURRENCY": "SEK"}
            rows["BANK_STATEMENT"].append({"STATEMENT_ID": sid, "MESSAGE_TYPE": kind})
            rows["BANK_ENTRY"].append({**of, "ACCOUNT_ID": sid, "ACCT_SVCR_REF": "BGC000000001", "BOOKING_DATE": "2027-01-18",
                                       "AMOUNT": Decimal("500.00"), "SIGNED_AMOUNT": Decimal("500.00")})
            rows["BANK_TRANSACTION"].append(of)
        spark.sql("CREATE SCHEMA IF NOT EXISTS pay")
        kind = lambda c: ("decimal(18,2)" if c in bank_parse.DECIMAL_COLUMNS else "int" if c in bank_parse.INTEGER_COLUMNS else "string")   # noqa: E731
        for t, cols in bank_parse.TABLES.items():
            spark.createDataFrame([tuple(r.get(c) for c in cols) for r in rows[t]], ", ".join(f"`{c}` {kind(c)}" for c in cols)) \
                .write.format("parquet").mode("overwrite").saveAsTable(f"pay.{t.lower()}")
        spark.createDataFrame([], ", ".join(f"`{c}` {'decimal(18,2)' if c == 'AMOUNT' else 'string'}" for c in payment_refs.INVOICE_COLUMNS)) \
            .write.format("parquet").saveAsTable("pay.payment_invoice")
        view = spark.sql(payment_refs.view_sql(spark_sql, silver="pay"))
        assert _written_out(view) < 1_000_000          # 0.24 million; 7.6 million, and no memory left, while the check digits were inlined
        got = view.collect()
        assert [r["PAYMENT_KEY"].split("|")[0] for r in got] == ["bg"]
        assert spark.sql(payment_refs.maybe_sql(spark_sql, silver="pay")).collect() == []
    finally:
        spark.stop()


def test_nbdoc1_the_notebook_guide_runs_as_written(tmp_path, monkeypatch):
    """Round NBDOC1: the PySpark cells of docs/USE-IN-A-NOTEBOOK.md, one after another in one namespace, print what the
    page says they print. Step 9 meets invented answers from Fabric; its dry run sends no write, its create exactly one.
    The page's SQL cell runs on pandas here (tests/test_nbdoc1_notebook_guide.py runs it without)."""
    import sys

    import notebook_guide as guide
    pandas = pytest.importorskip("pandas")
    monkeypatch.setitem(sys.modules, "notebookutils", guide.NotebookUtils())
    fabric = guide.FakeFabric().install(monkeypatch)
    spark = _spark(tmp_path, "krusgraph-nbdoc1-test")
    try:
        spark.sql("CREATE SCHEMA IF NOT EXISTS dbo")          # what a lakehouse with schemas has; seed looks for it
        assert sum(seed.seed(spark, "shop").values()) == 272
        found = guide.blocks()
        ns = {"spark": spark}
        assert guide.run([b for b in found if b["kind"] == "spark"], ns, tmp_path / "lakehouse") == 7
        kept = tmp_path / "lakehouse" / "Files" / "krusgraph"
        assert {"shop_model", "ontology", "silver_notebook.py", "gold_views.sql"} == {p.name for p in kept.iterdir()}
        assert (kept / "gold_views.sql").read_text(encoding="utf-8").count("CREATE OR REPLACE MATERIALIZED LAKE VIEW") == 3
        compile((kept / "silver_notebook.py").read_text(encoding="utf-8"), "silver_notebook.py", "exec")
        dry, create = [b for b in found if b["kind"] == "fabric"]
        guide.run([dry], ns, tmp_path)
        assert fabric.calls and not fabric.writes             # the dry run asks Fabric, and creates nothing
        guide.run([create], ns, tmp_path)
        assert [path for path, _ in fabric.writes] == ["graphQLApis"] and ns["made"]["result"]["mode"] == "created"
        rows = [str(r["name"]) for r in spark.sql("SELECT name FROM shop.customers").collect()]
        assert rows and not any(name in json.dumps(decode(ns["draft"]["definition"])) for name in rows)      # names of columns, no rows
        guide.run([b for b in found if b["kind"] == "sql"],
                  {"notebookutils": guide.NotebookUtils(lambda cols, data: pandas.DataFrame(data, columns=cols))}, tmp_path)
    finally:
        spark.stop()


def test_nbdoc1_a_schema_given_alone_is_the_schema_that_is_read(tmp_path):
    """Round NBDOC1: plan_from(spark=spark, schema="shop") read Spark's current schema and called it shop: an empty plan, or
    another schema's tables under the wrong name. Another catalog or lakehouse is named in `database`."""
    from fabric_backend import plan_from
    from fabric_backend.schema import Schema
    spark = _spark(tmp_path, "krusgraph-nbdoc1-schema-test")
    try:
        for name in ("dbo", "shop"):
            spark.sql(f"CREATE SCHEMA IF NOT EXISTS {name}")
        spark.createDataFrame([(1, 2)], "order_id int, customer_id int").write.saveAsTable("shop.orders")
        spark.createDataFrame([(2,)], "customer_id int").write.saveAsTable("shop.customers")
        spark.createDataFrame([(1,)], "invoice_id int").write.saveAsTable("default.invoices")
        p = plan_from(spark=spark, schema="shop")
        assert sorted(t.name for t in p.schema) == ["customers", "orders"] and p.schema.schema == "shop"
        assert [(r.source, r.target) for r in p.relationships] == [("orders", "customers")]
        assert sorted(t.name for t in plan_from(spark=spark, schema="shop", database="spark_catalog.shop").schema) == ["customers", "orders"]
        assert [t.name for t in Schema.from_spark(spark)] == ["invoices"]             # no schema: Spark's current one, as before
        with pytest.raises(Exception, match="SCHEMA_NOT_FOUND"):
            plan_from(spark=spark, schema="nope")
    finally:
        spark.stop()


@pytest.mark.parametrize("shape", ["invoices", "sap"])
def test_dso1_the_late_payers_notebook_runs_in_pyspark_and_writes_its_two_marked_tables(shape, tmp_path):
    """DSO1 (1 January 2027): the drafted notebook's cells as written, on the invented ledger saved as tables; the lists are
    those of the plain-Python run, and a table of the same name that the notebook did not write is left alone."""
    pytest.importorskip("pyspark")
    from pyspark.sql import SparkSession

    from fabric_backend import late_payers as L, late_payers_core as C, late_payers_demo as D, late_payers_example as X
    from fabric_backend import notebook as NB
    from fabric_backend.schema import Column, Schema, Table
    spark = (SparkSession.builder.master("local[1]").appName("krusgraph-late-payers-test")
             .config("spark.sql.warehouse.dir", str(tmp_path / "warehouse")).config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "2").getOrCreate())
    try:
        data = D.tables() if shape == "invoices" else D.sap_tables()
        spark.sql("CREATE SCHEMA IF NOT EXISTS erp")
        for t, rows in data.items():
            cols = list(rows[0])
            kinds = ", ".join(f"`{c}` " + ("double" if isinstance(rows[0][c], float) else "int" if isinstance(rows[0][c], (int, bool)) else "string")
                              for c in cols)
            spark.createDataFrame([tuple(int(r[c]) if isinstance(r[c], bool) else r[c] for c in cols) for r in rows], kinds) \
                .write.format("parquet").mode("overwrite").saveAsTable(f"erp.{t}")
        schema = Schema({t: Table(t, [Column(c, "varchar") for c in rows[0]]) for t, rows in data.items()})
        info = dict(workspace_id="w", item_id="lh-1", item_name="lh", schema="erp", schemas_enabled=True)
        cells = NB.parse(L.notebook_source(L.spec(plan(schema), info, f"late_{shape}")))

        def run(more=""):
            ns = {"spark": spark}
            for kind, code in cells:
                if kind == "parameters":
                    code += f"\nAS_OF = {D.AS_OF.isoformat()!r}\nTABLE_FORMAT = 'parquet'\n" + more
                    code += "CREDIT_MEMO_TYPES = ['ZC']\n" if shape == "sap" else ""
                if kind != "markdown":
                    exec(code, ns)                                                 # noqa: S102 - the drafted notebook's own cells
            return ns
        ns, want = run(), X.run()
        for cur in want["lists"]:
            assert ns["R"]["lists"][cur]["rule"] == want["lists"][cur]["rule"] and ns["R"]["lists"][cur]["simple"] == want["lists"][cur]["simple"]
        assert C.said(ns["R"]) == C.said(want)
        got = spark.sql(f"SELECT customer, currency, place_by_rule, place_by_overdue, overdue FROM late_{shape}.late_payers_customers ORDER BY currency, place_by_rule").collect()
        assert [(r[0], r[2], r[3], r[4]) for r in got if r[1] == "SEK"] == [
            (c["customer"], n, 1 + [s["customer"] for s in want["lists"]["SEK"]["simple"]].index(c["customer"]), c["overdue"])
            for n, c in enumerate(want["lists"]["SEK"]["rule"], 1)]
        assert spark.sql(f"SELECT COUNT(*) FROM late_{shape}.late_payers_open_invoices").collect()[0][0] == len(want["expected"])
        run()                                                                      # a second run replaces its own tables
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS mine_{shape}")
        spark.sql(f"CREATE TABLE mine_{shape}.late_payers_customers USING parquet AS SELECT 1 AS kept")
        with pytest.raises(ValueError, match="was not written by this notebook; nothing was written"):
            run(f"OUTPUT_SCHEMA = 'mine_{shape}'\n")
        assert spark.sql(f"SELECT kept FROM mine_{shape}.late_payers_customers").collect()[0][0] == 1
    finally:
        spark.stop()
