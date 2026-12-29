"""COLLIN1: hand-worked column mappings, written from the SQL by hand before the engine was run on them.

Each case: a name, the files in the order they are opened, the options, what each target column comes from, and words that
must stand under "Not read" (or None: nothing may stand there). A target is written "kinds < origins": the kinds of the
steps straight into the column, and every column the trace ends at. "?" among the origins: the trace says that a part of
the answer is not certain. "-": no column feeds it.
"""
S, T = "a.sql", "b.sql"

CASES = [
    ("rename, copy, cast, constant and calculation", {S: """
CREATE VIEW dbo.v AS
SELECT o.id, o.amount AS net, CAST(o.placed AS date) AS placed, 'SE' AS country, o.amount * 1.25 AS gross
FROM dbo.orders AS o;"""}, {}, {
        "dbo.v.id": "copied < dbo.orders.id", "dbo.v.net": "renamed < dbo.orders.amount", "dbo.v.placed": "cast < dbo.orders.placed",
        "dbo.v.country": "constant < -", "dbo.v.gross": "calculated < dbo.orders.amount"}, None),
    ("a CTE used twice", {S: """
CREATE VIEW dbo.v AS
WITH m AS (SELECT cust, SUM(amt) AS total FROM dbo.sales GROUP BY cust)
SELECT a.cust, a.total AS mine, b.total AS theirs
FROM m a JOIN m b ON a.cust <> b.cust"""}, {}, {
        "dbo.v.cust": "copied < dbo.sales.cust", "dbo.v.mine": "renamed < dbo.sales.amt", "dbo.v.theirs": "renamed < dbo.sales.amt"}, None),
    ("the same column name from two joined tables", {S: """
CREATE VIEW dbo.v AS
SELECT c.name AS customer, p.name AS product, l.qty
FROM dbo.lines l JOIN dbo.customers c ON c.id = l.cust JOIN dbo.products p ON p.id = l.prod"""}, {}, {
        "dbo.v.customer": "renamed < dbo.customers.name", "dbo.v.product": "renamed < dbo.products.name", "dbo.v.qty": "copied < dbo.lines.qty"}, None),
    ("an unqualified column that could be in either table", {S: """
CREATE VIEW dbo.v AS SELECT o.id, status FROM dbo.orders o JOIN dbo.customers c ON c.id = o.cust"""}, {}, {
        "dbo.v.id": "copied < dbo.orders.id", "dbo.v.status": "not certain < ?"}, ["status"]),
    ("the same, with the tables' columns given", {S: """
CREATE VIEW dbo.v AS SELECT o.id, status FROM dbo.orders o JOIN dbo.customers c ON c.id = o.cust"""},
     {"columns": "dbo.orders.id\ndbo.orders.cust\ndbo.orders.status\ndbo.customers.id\ndbo.customers.name"}, {
        "dbo.v.id": "copied < dbo.orders.id", "dbo.v.status": "copied < dbo.orders.status"}, None),
    ("an alias that shadows a table and a column", {S: """
CREATE VIEW dbo.v AS
SELECT customers.amount AS amount, orders.name AS id
FROM dbo.orders customers JOIN dbo.customers orders ON orders.id = customers.cust"""}, {}, {
        "dbo.v.amount": "copied < dbo.orders.amount", "dbo.v.id": "renamed < dbo.customers.name"}, None),
    ("UNION with different names", {S: """
CREATE VIEW dbo.v AS
SELECT id, bought AS happened FROM dbo.orders
UNION ALL
SELECT return_no, sent_back FROM dbo.returns"""}, {}, {
        "dbo.v.id": "copied renamed < dbo.orders.id dbo.returns.return_no",
        "dbo.v.happened": "renamed < dbo.orders.bought dbo.returns.sent_back"}, None),
    ("nested aggregates", {S: """
CREATE VIEW dbo.v AS
SELECT x.region, AVG(x.total) AS mean_total, COUNT(*) AS n
FROM (SELECT region, cust, SUM(amt) AS total FROM dbo.sales GROUP BY region, cust) x
GROUP BY x.region"""}, {}, {
        "dbo.v.region": "copied < dbo.sales.region", "dbo.v.mean_total": "aggregated < dbo.sales.amt", "dbo.v.n": "aggregated < -"}, None),
    ("a window", {S: """
CREATE VIEW dbo.v AS
SELECT s.id, ROW_NUMBER() OVER (PARTITION BY s.cust ORDER BY s.placed DESC) AS rn, SUM(s.amt) OVER (PARTITION BY s.cust) AS cust_total
FROM dbo.sales s"""}, {}, {
        "dbo.v.id": "copied < dbo.sales.id", "dbo.v.rn": "window < dbo.sales.cust dbo.sales.placed",
        "dbo.v.cust_total": "window < dbo.sales.amt dbo.sales.cust"}, None),
    ("CASE", {S: """
CREATE VIEW dbo.v AS SELECT CASE WHEN o.status = 'C' THEN 0 ELSE o.amount END AS open_amount FROM dbo.orders o"""}, {}, {
        "dbo.v.open_amount": "calculated < dbo.orders.status dbo.orders.amount"}, None),
    ("COALESCE over two sources", {S: """
CREATE VIEW dbo.v AS SELECT COALESCE(c.email, l.email, 'none') AS email FROM dbo.crm c FULL JOIN dbo.leads l ON l.id = c.id"""}, {}, {
        "dbo.v.email": "calculated < dbo.crm.email dbo.leads.email"}, None),
    ("a self join", {S: """
CREATE VIEW dbo.v AS SELECT e.name, m.name AS boss FROM dbo.staff e LEFT JOIN dbo.staff m ON m.id = e.boss_id"""}, {}, {
        "dbo.v.name": "copied < dbo.staff.name", "dbo.v.boss": "renamed < dbo.staff.name"}, None),
    ("SELECT * without a known table, and a column used further on", {S: """
CREATE VIEW dbo.bronze AS SELECT * FROM src.orders;
GO
CREATE VIEW dbo.v AS SELECT b.amount AS net FROM dbo.bronze b"""}, {}, {
        "dbo.v.net": "renamed < src.orders.amount", "dbo.bronze.*": "not certain < ?"}, ["SELECT *"]),
    ("SELECT * from a table whose columns the files give", {S: """
CREATE TABLE src.orders (id int, amount decimal(10,2));
GO
CREATE VIEW dbo.v AS SELECT *, amount * 2 AS twice FROM src.orders"""}, {}, {
        "dbo.v.id": "copied < src.orders.id", "dbo.v.amount": "copied < src.orders.amount", "dbo.v.twice": "calculated < src.orders.amount"}, None),
    ("quoted and mixed-case names", {S: """
CREATE VIEW [dbo].[Order Report] AS
SELECT O.[Order Id] AS "Id", o.AMOUNT, [select] AS [from] FROM [dbo].[Raw Orders] AS O"""}, {}, {
        "dbo.Order Report.Id": "renamed < dbo.Raw Orders.Order Id", "dbo.Order Report.AMOUNT": "copied < dbo.Raw Orders.AMOUNT",
        "dbo.Order Report.from": "renamed < dbo.Raw Orders.select"}, None),
    ("temp tables", {S: """
SELECT id, amt INTO #t FROM dbo.sales WHERE amt > 0
INSERT INTO dbo.big (id, total) SELECT id, SUM(amt) FROM #t GROUP BY id
DROP TABLE #t"""}, {}, {
        "dbo.big.id": "copied < dbo.sales.id", "dbo.big.total": "aggregated < dbo.sales.amt"}, None),
    ("a temp table made twice under one name", {S: """
SELECT id, amt INTO #t FROM dbo.sales;
INSERT INTO dbo.one (id, x) SELECT id, amt FROM #t;
DROP TABLE #t;
SELECT id, cost AS amt INTO #t FROM dbo.costs;
INSERT INTO dbo.two (id, x) SELECT id, amt FROM #t;"""}, {}, {
        "dbo.one.x": "renamed < dbo.sales.amt", "dbo.two.x": "renamed < dbo.costs.cost", "dbo.two.id": "copied < dbo.costs.id"}, None),
    ("a table written twice", {S: """
INSERT INTO dbo.all_events (id, happened) SELECT id, placed FROM dbo.orders;
INSERT INTO dbo.all_events (id, happened) SELECT return_no, sent_back FROM dbo.returns;"""}, {}, {
        "dbo.all_events.id": "copied renamed < dbo.orders.id dbo.returns.return_no",
        "dbo.all_events.happened": "renamed < dbo.orders.placed dbo.returns.sent_back"}, None),
    ("a table written from scratch in two files", {S: "CREATE TABLE dbo.t AS SELECT a AS x FROM dbo.p", T: "CREATE TABLE dbo.t AS SELECT b AS x FROM dbo.q",
                                                  "c.sql": "CREATE VIEW dbo.v AS SELECT x AS y FROM dbo.t"}, {}, {
        "dbo.v.y": "renamed < ?"}, ["from scratch"]),
    ("a loop between two views", {S: """
CREATE VIEW dbo.a AS SELECT x, y FROM dbo.b;
GO
CREATE VIEW dbo.b AS SELECT x, 1 AS y FROM dbo.a;"""}, {}, {
        "dbo.a.x": "copied < ?", "dbo.a.y": "copied < -"}, ["loop"]),
    ("an update that reads what the table had before", {S: """
INSERT INTO dbo.t (a, b) SELECT a, 0 FROM dbo.src;
UPDATE dbo.t SET b = a * 2;
UPDATE dbo.t SET a = z.v FROM dbo.t JOIN dbo.z z ON z.id = dbo.t.a;"""}, {}, {
        "dbo.t.b": "constant calculated < dbo.src.a", "dbo.t.a": "copied renamed < dbo.src.a dbo.z.v"}, None),
    ("three-part names", {S: """
CREATE VIEW gold.dbo.v AS SELECT silver.dbo.orders.id, s.amt FROM silver.dbo.orders JOIN bronze.dbo.sales s ON s.id = silver.dbo.orders.id"""}, {}, {
        "gold.dbo.v.id": "copied < silver.dbo.orders.id", "gold.dbo.v.amt": "copied < bronze.dbo.sales.amt"}, None),
    ("a short name and a long one are not joined by guess", {S: "CREATE VIEW dbo.v AS SELECT o.id FROM orders o", T: "CREATE VIEW dbo.orders AS SELECT o.no AS id FROM raw.orders o"}, {}, {
        "dbo.v.id": "copied < orders.id"}, ["same"]),
    ("comments and strings that hold SQL", {S: """
/* CREATE VIEW dbo.no AS SELECT a FROM b; /* nested */ GO */
-- INSERT INTO dbo.no SELECT * FROM x;
CREATE VIEW dbo.v AS
SELECT o.id, -- , o.secret
       'SELECT x FROM y; GO' AS note, o.a /* + o.b */ AS a
FROM dbo.orders o"""}, {}, {
        "dbo.v.id": "copied < dbo.orders.id", "dbo.v.note": "constant < -", "dbo.v.a": "copied < dbo.orders.a"}, None),
    ("a broken statement in the middle", {S: """
CREATE VIEW dbo.v1 AS SELECT o.id FROM dbo.orders o;
GO
CREATE VIEW dbo.v2 AS SELECT o.id, FROM WHERE dbo.orders o;
GO
CREATE VIEW dbo.v3 AS SELECT v.id AS i, w.id AS j FROM dbo.v1 v JOIN dbo.v2 w ON w.id = v.id;"""}, {}, {
        "dbo.v1.id": "copied < dbo.orders.id", "dbo.v3.i": "renamed < dbo.orders.id", "dbo.v3.j": "renamed < ?"}, ["dbo.v2"]),
    ("MERGE", {S: """
MERGE INTO dbo.dim AS t USING (SELECT cust_no, UPPER(name) AS name FROM dbo.stage) AS s ON t.cust_no = s.cust_no
WHEN MATCHED THEN UPDATE SET t.name = s.name, changed = GETDATE()
WHEN NOT MATCHED THEN INSERT (cust_no, name) VALUES (s.cust_no, s.name);"""}, {}, {
        "dbo.dim.cust_no": "copied < dbo.stage.cust_no", "dbo.dim.name": "copied < dbo.stage.name", "dbo.dim.changed": "calculated < -"}, None),
    ("a scalar subquery and CROSS APPLY", {S: """
CREATE VIEW dbo.v AS
SELECT o.id, (SELECT MAX(l.sent) FROM dbo.lines l WHERE l.order_id = o.id) AS last_sent, q.price
FROM dbo.orders o CROSS APPLY (SELECT TOP 1 p.price FROM dbo.prices p WHERE p.item = o.item ORDER BY p.since DESC) q"""}, {}, {
        "dbo.v.id": "copied < dbo.orders.id", "dbo.v.last_sent": "aggregated < dbo.lines.sent", "dbo.v.price": "copied < dbo.prices.price"}, None),
    ("INSERT without a column list", {S: "INSERT INTO dbo.t SELECT a, b FROM dbo.s"}, {}, {
        "dbo.t.column 1": "not certain < ? dbo.s.a"}, ["dbo.t"]),
    ("INSERT without a column list, table known, one identity column", {S: """
CREATE TABLE dbo.t (id int IDENTITY(1,1), x int, y int);
INSERT INTO dbo.t SELECT a, b FROM dbo.s"""}, {}, {
        "dbo.t.x": "renamed < dbo.s.a", "dbo.t.y": "renamed < dbo.s.b"}, None),
    ("a recursive CTE", {S: """
CREATE VIEW dbo.v AS
WITH tree AS (
  SELECT id, boss, 0 AS depth FROM dbo.staff WHERE boss IS NULL
  UNION ALL
  SELECT s.id, s.boss, t.depth + 1 FROM dbo.staff s JOIN tree t ON t.id = s.boss)
SELECT id, depth FROM tree"""}, {}, {
        "dbo.v.id": "copied < dbo.staff.id", "dbo.v.depth": "copied < -"}, None),
    ("PIVOT is not read", {S: """
CREATE VIEW dbo.v AS SELECT p.cust, p.[2025] AS y25 FROM (SELECT cust, yr, amt FROM dbo.sales) s PIVOT (SUM(amt) FOR yr IN ([2025],[2026])) p"""}, {}, {
        "dbo.v.y25": "renamed < ?"}, ["PIVOT"]),
    ("dynamic SQL is not read", {S: "EXEC('INSERT INTO dbo.t (a) SELECT b FROM dbo.s')\nCREATE VIEW dbo.v AS SELECT s.b FROM dbo.s s"}, {}, {
        "dbo.v.b": "copied < dbo.s.b"}, ["EXEC"]),
    ("a procedure without semicolons", {S: """
CREATE OR ALTER PROCEDURE dbo.load @from date = NULL AS
BEGIN
  SET NOCOUNT ON
  DECLARE @n int = 0
  IF @from IS NULL SET @from = '2020-01-01'
  TRUNCATE TABLE gold.sales
  ;WITH x AS (SELECT cust, SUM(CASE WHEN kind = 'R' THEN -amt ELSE amt END) AS net FROM silver.sales WHERE placed >= @from GROUP BY cust)
  INSERT INTO gold.sales (cust, net, loaded)
  SELECT x.cust, x.net, @from FROM x
  UPDATE g SET g.segment = c.segment FROM gold.sales g INNER JOIN silver.customers c ON c.id = g.cust
END
GO"""}, {}, {
        "gold.sales.cust": "copied < silver.sales.cust", "gold.sales.net": "copied < silver.sales.amt silver.sales.kind",
        "gold.sales.loaded": "calculated < -", "gold.sales.segment": "copied < silver.customers.segment"}, None),
    ("Spark SQL: USING, a lateral alias and LATERAL VIEW", {S: """
CREATE OR REPLACE TABLE gold.t USING DELTA AS
SELECT id, o.price * o.qty AS net, x AS tag FROM silver.orders o LEFT JOIN silver.extra USING (id) LATERAL VIEW explode(o.tags) e AS x;
CREATE OR REPLACE TEMP VIEW tmp AS SELECT `net` + 1 AS `net plus` FROM gold.t;
INSERT OVERWRITE gold.u SELECT `net plus` AS n FROM tmp;"""}, {"dialect": "spark", "columns": "gold.u.n"}, {
        "gold.t.id": "copied < silver.orders.id", "gold.t.net": "calculated < silver.orders.price silver.orders.qty",
        "gold.t.tag": "renamed < silver.orders.tags", "gold.u.n": "renamed < silver.orders.price silver.orders.qty"}, None),
    ("a table variable and a scalar variable", {S: """
DECLARE @t TABLE (id int, v int)
INSERT INTO @t SELECT s.id, s.v FROM dbo.s s
DECLARE @x int
SELECT @x = MAX(v) FROM @t
INSERT INTO dbo.r (id, v) SELECT id, v FROM @t"""}, {}, {
        "dbo.r.id": "copied < dbo.s.id", "dbo.r.v": "copied < dbo.s.v"}, None),
    ("files in the wrong order", {S: "CREATE VIEW gold.v AS SELECT m.total FROM silver.m m",
                                  T: "CREATE VIEW silver.m AS SELECT SUM(r.amt) AS total FROM bronze.r r"}, {}, {
        "gold.v.total": "copied < bronze.r.amt"}, None),
    ("a correlated name that may belong outside", {S: """
CREATE VIEW dbo.v AS SELECT o.id, (SELECT MAX(sent) FROM dbo.lines l WHERE l.order_id = o.id) AS last_sent FROM dbo.orders o"""}, {}, {
        "dbo.v.last_sent": "aggregated < ?"}, ["sent"]),
]


def ipynb(*cells, language="python"):
    import json
    return json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": "synapse_pyspark"}, "microsoft": {"language": language}},
                       "cells": [{"cell_type": "code", "metadata": {}, "source": c.strip("\n").splitlines(keepends=True)} for c in cells]})


GIT = """# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   }
# META }

# MARKDOWN ********************

# ## Orders to silver

# CELL ********************

from pyspark.sql import functions as F
bronze = spark.read.table("bronze.orders")
silver = (bronze
    .withColumnRenamed("ordno", "order_id")
    .withColumn("amount", F.col("amount").cast("decimal(18,2)"))
    .filter(F.col("order_id").isNotNull()))
silver.write.mode("overwrite").saveAsTable("silver.orders")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE OR REPLACE TABLE gold.per_customer AS
# MAGIC SELECT o.customer, SUM(o.amount) AS total
# MAGIC FROM silver.orders o
# MAGIC GROUP BY o.customer
"""

CASES += [
    ("a notebook in Fabric's Git format: DataFrames, then %%sql", {"notebook-content.py": GIT}, {}, {
        "silver.orders.order_id": "renamed < bronze.orders.ordno", "silver.orders.amount": "cast < bronze.orders.amount",
        "gold.per_customer.customer": "copied < bronze.orders.customer", "gold.per_customer.total": "aggregated < bronze.orders.amount",
        "silver.orders.customer": "copied < bronze.orders.customer"}, ["bronze.orders"]),
    ("an .ipynb: spark.sql with a query, a temporary view, and a join with groupBy", {"n.ipynb": ipynb("""
from pyspark.sql.functions import col, sum as s_, count, lit
from pyspark.sql import functions as F
lines = spark.sql("SELECT order_id, qty * price AS net FROM silver.lines")
lines.createOrReplaceTempView("l")
""", """
orders = spark.table("silver.orders")
out = (orders.join(lines, "order_id", "left")
    .groupBy("customer_id")
    .agg(s_("net").alias("net"), count("*").alias("n"), F.max(orders.placed).alias("last")))
out.write.mode("overwrite").format("delta").saveAsTable("gold.customers")
""", """
%%sql
INSERT INTO gold.log (net) SELECT net FROM l
""")}, {"columns": "silver.orders: order_id, customer_id, placed"}, {
        "gold.customers.customer_id": "copied < silver.orders.customer_id", "gold.customers.net": "aggregated < silver.lines.price silver.lines.qty",
        "gold.customers.n": "aggregated < -", "gold.customers.last": "aggregated < silver.orders.placed", "gold.log.net": "copied < silver.lines.price silver.lines.qty"}, None),
    ("a join on an expression, then select from each side", {"n.ipynb": ipynb("""
import pyspark.sql.functions as F
from pyspark.sql.window import Window
o = spark.read.table("s.orders").alias("o")
c = spark.read.table("s.customers").alias("c")
w = Window.partitionBy("c.id").orderBy(F.col("o.placed").desc())
r = o.join(c, F.col("o.cust") == F.col("c.id"), "inner").select("o.id", F.col("c.name").alias("customer"), F.row_number().over(w).alias("rn"),
    F.when(F.col("o.status") == "C", F.lit(0)).otherwise(F.col("o.amount")).alias("open"), (o["amount"] * 1.25).alias("gross"))
r.write.saveAsTable("g.r", mode="overwrite")
""")}, {}, {"g.r.id": "copied < s.orders.id", "g.r.customer": "renamed < s.customers.name", "g.r.rn": "window < s.customers.id s.orders.placed",
              "g.r.open": "calculated < s.orders.amount s.orders.status", "g.r.gross": "calculated < s.orders.amount"}, None),
    ("a column after a join that could be from either side", {"n.ipynb": ipynb("""
a = spark.table("s.a")
b = spark.table("s.b")
a.join(b, a.id == b.id).select(a.id, "status").write.saveAsTable("g.r")
""")}, {}, {"g.r.id": "copied < s.a.id", "g.r.status": "copied < ?"}, ["status"]),
    ("what is not a plain form is not read", {"n.ipynb": ipynb("""
import pyspark.sql.functions as F
df = spark.table("s.a")
df = clean(df)
df.select("x").write.saveAsTable("g.one")
""", """
for t in ["p", "q"]:
    spark.table(t).write.saveAsTable("g." + t)
""", """
name = input()
spark.sql(f"INSERT INTO g.two SELECT a FROM {name}")
""")}, {}, {"g.one.x": "copied < ?"}, ["clean", "a loop", "put together while"]),
    ("a table name in a variable, and one in a parameter cell", {"n.ipynb": ipynb("""
schema = "silver"
spark.table(f"{schema}.a").select("x").write.saveAsTable("g.one")
""")}, {}, {"g.one.x": "copied < silver.a.x"}, None),
    ("spark.sql that writes, and the same DataFrame changed twice", {"n.ipynb": ipynb('''
spark.sql("""
  CREATE OR REPLACE TABLE silver.x AS
  SELECT id, a + b AS ab FROM bronze.x
""")
d = spark.table("silver.x").withColumn("ab", __import__("pyspark").sql.functions.col("ab"))
''', '''
from pyspark.sql.functions import *
d = spark.table("silver.x")
d = d.withColumn("twice", col("ab") * 2).withColumn("ab", col("twice") + col("ab"))
d.drop("twice").write.mode("append").saveAsTable("gold.x")
''')}, {}, {"gold.x.id": "copied < bronze.x.id", "gold.x.ab": "calculated < bronze.x.a bronze.x.b"}, ["DataFrame d"]),
]

CASES += [
    ("an alias after select and groupBy, and a column with the alias's name", {"n.ipynb": ipynb("""
s = spark.table("d.sale")
d = spark.table("d.date")
r = (s.alias("sale").join(d.alias("date"), s.dkey == d.Date)
  .select("date.Date", "date.Day", "sale.Amount")
  .groupBy("date.Date", "date.Day").sum("sale.Amount")
  .withColumnRenamed("sum(Amount)", "Total"))
r.write.mode("overwrite").saveAsTable("g.r")
""")}, {}, {"g.r.Day": "copied < d.date.Day", "g.r.Date": "copied < d.date.Date", "g.r.Total": "renamed < d.sale.Amount"}, None),
    ("storage options, hints and a compound assignment that the parser stops at", {"a.sql": """
CREATE TABLE dbo.f ([Id] int NOT NULL, [Order Date] date, Amount decimal(9,2),
  CONSTRAINT PK_f PRIMARY KEY NONCLUSTERED ([Id] ASC) ON [PS_Date] ([Order Date]), INDEX CCX CLUSTERED COLUMNSTORE);
GO
INSERT dbo.f WITH (TABLOCK) ([Id], Amount) SELECT s.i, s.a FROM dbo.s AS s;
UPDATE f SET f.Amount -= t.Fee FROM dbo.f AS f JOIN dbo.t AS t ON t.i = f.Id;
CREATE TABLE dbo.h WITH (DISTRIBUTION = ROUND_ROBIN, CLUSTERED COLUMNSTORE INDEX) AS SELECT * FROM dbo.f;
"""}, {"dialect": "tsql"}, {"dbo.f.Id": "renamed < dbo.s.i", "dbo.h.Id": "copied < dbo.s.i", "dbo.h.Amount": "copied < dbo.s.a dbo.t.Fee"}, None),
    ("a materialized lake view with a constraint", {"n.ipynb": ipynb("""
CREATE MATERIALIZED LAKE VIEW IF NOT EXISTS silver.clean
(CONSTRAINT c CHECK (id IS NOT NULL) ON MISMATCH DROP)
PARTITIONED BY (id) COMMENT "x"
AS SELECT DISTINCT(o.id) AS id, UPPER(o.city) AS city FROM bronze.o o;
""", language="sparksql")}, {}, {"silver.clean.id": "copied < bronze.o.id", "silver.clean.city": "calculated < bronze.o.city"}, None),
]
