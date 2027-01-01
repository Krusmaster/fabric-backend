"""CHKSRC1: run what /check writes for MySQL, MariaDB, Databricks and Snowflake, and record the answers.

    python tools/check_sources_live.py mysql mariadb databricks snowflake            # run, compare with the recordings
    python tools/check_sources_live.py mysql --record                                # run, write the recordings again

One invented shop (SHOP below) with planted faults is made in each, so the four answers can be compared:

    mysql, mariadb   a server of its own in a temporary directory (a Unix socket, no port). Both queries, the queries that
                     list broken rows and the proposed SQL are run. mysqld / mariadbd on the PATH, or unpacked under
                     MYSQL_ROOT / MARIADB_ROOT
    databricks       not Databricks: Apache Spark on this machine (pyspark). The catalog query runs unchanged over invented
                     tables with the columns Databricks documents for information_schema; the counting query and the
                     queries that list broken rows run unchanged on the shop's tables; the proposed SQL is only parsed
    snowflake        not Snowflake: DuckDB on this machine. The last SELECT of the catalog query runs over invented tables
                     with the documented columns after the replacements in SNOWFLAKE_AS_DUCKDB; the counting query is
                     translated by sqlglot; the proposed SQL is only parsed (sqlglot's Snowflake dialect)

It connects to no other database and to no cloud account. CI runs none of this: tests/test_chksrc1_check_sources.py reads
the recordings in tests/fixtures/chksrc1/ and compares the hash of the SQL written today with the SQL that was run.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIX = ROOT / "tests" / "fixtures" / "chksrc1"
ENGINES = ("mysql", "mariadb", "databricks", "snowflake")
ODD = "Payment's `log\" Åäö"


def _shop() -> dict:
    """{table: {cols: [(name, type, nullable)], pk, uniques, fks: [(name, cols, target, target cols)], rows}}"""
    n = range
    return {
        "customers": {"cols": [("id", "bigint", 1), ("name", "text", 1), ("referred_by", "bigint", 1)],            # no key declared; holds
                      "rows": [(i, f"Customer {i}", i // 2 or None) for i in n(1, 101)]},
        "orders": {"cols": [("id", "bigint", 0), ("customer_id", "bigint", 1), ("placed_on", "date", 1)], "pk": ["id"],
                   "rows": [(i, 9000 + i if i <= 7 else i % 100 + 1, "2026-01-01") for i in n(1, 501)]},            # 7 of 500 point at nothing
        "categories": {"cols": [("id", "int", 0), ("name", "text", 1), ("parent_id", "int", 1)], "pk": ["id"],       # points at itself
                       "fks": [("categories_parent_fk", ["parent_id"], "categories", ["id"])],
                       "rows": [(i, f"Category {i}", i // 3 or None) for i in n(1, 13)]},
        "products": {"cols": [("id", "int", 0), ("sku", "text", 1), ("category_id", "int", 1)], "pk": ["id"], "uniques": [("products_sku", ["sku"])],
                     "rows": [(i, f"SKU-{i}", i % 12 + 1) for i in n(1, 41)]},
        "order_items": {"cols": [("order_id", "bigint", 0), ("line_no", "int", 0), ("product_id", "int", 1), ("qty", "int", 1)], "pk": ["order_id", "line_no"],
                        "fks": [("order_items_order_fk", ["order_id"], "orders", ["id"])],                           # declared, and 2 rows point at nothing
                        "rows": [(o if o <= 500 else 9500, i, (o + i) % 40 + 1, i) for o in n(1, 502) for i in (1, 2)]},
        "shipments": {"cols": [("id", "bigint", 0), ("order_id", "bigint", 1), ("line_no", "int", 1)], "pk": ["id"],  # composite: 3 empty, 2 with a part only
                      "fks": [("shipments_line_fk", ["order_id", "line_no"], "order_items", ["order_id", "line_no"])],
                      "rows": [(i, None if i <= 3 else i, None if i <= 5 else 1) for i in n(1, 61)]},
        "Invoice": {"cols": [("Id", "bigint", 1), ("OrderId", "bigint", 1), ("Total", "decimal", 1)],                # 3 repeat a key, 2 have none
                    "rows": [(None if i > 198 else 1 if i > 195 else i, i, i) for i in n(1, 201)]},
        "InvoiceLine": {"cols": [("Id", "bigint", 1), ("InvoiceId", "bigint", 1), ("Amount", "decimal", 1)],         # 2 rows find the repeated key
                        "rows": [(i, 1 if i <= 2 else i, 5) for i in n(1, 101)]},
        ODD: {"cols": [("id", "bigint", 1), ("order`\"id", "bigint", 1), ("customer_id", "bigint", 1)],
              "rows": [(i, i, i % 100 + 1) for i in n(1, 51)]},
        "group": {"cols": [("id", "int", 1), ("select", "int", 1), ("order_id", "bigint", 1)], "rows": [(i, i, i) for i in n(1, 11)]},    # reserved words
        "labels": {"cols": [("id", "text", 0), ("product_id", "text", 1)], "pk": ["id"], "rows": [(f"L{i}", str(i)) for i in n(1, 11)]},  # text against a number
        "carts": {"cols": [("id", "bigint", 0), ("customer_id", "bigint", 1)], "pk": ["id"], "rows": []},            # empty
    }


SHOP = _shop()
TYPES = {"mysql": {"text": "varchar(60)", "decimal": "decimal(12,2)"}, "databricks": {"text": "STRING", "decimal": "DECIMAL(12,2)"},
         "snowflake": {"text": "VARCHAR", "decimal": "DECIMAL(12,2)"}}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _lit(v) -> str:
    return "NULL" if v is None else str(v) if isinstance(v, int) else ("DATE " if str(v)[4:5] == str(v)[7:8] == "-" else "") + "'" + str(v).replace("'", "''") + "'"


def _create(q, types: dict, keys: bool, tail=lambda t: "", up=lambda n: n) -> list[str]:
    out = []
    for name, t in SHOP.items():
        lines = [f"{q(up(c))} {types.get(k, k)}{'' if null else ' NOT NULL'}" for c, k, null in t["cols"]]
        if keys:
            cols = lambda cs: ", ".join(q(c) for c in cs)
            lines += [f"PRIMARY KEY ({cols(t['pk'])})"] if t.get("pk") else []
            lines += [f"CONSTRAINT {q(n)} UNIQUE ({cols(cs)})" for n, cs in t.get("uniques", [])]
            lines += [f"CONSTRAINT {q(n)} FOREIGN KEY ({cols(cs)}) REFERENCES {q(to)} ({cols(tc)})" for n, cs, to, tc in t.get("fks", [])]
        out.append(f"CREATE TABLE {q(up(name))} ({', '.join(lines)}){tail(name)}")
    return out


def _insert(q, up=lambda n: n) -> list[str]:
    return [f"INSERT INTO {q(up(name))} VALUES " + ", ".join(f"({', '.join(map(_lit, r))})" for r in t["rows"]) for name, t in SHOP.items() if t["rows"]]


# ------------------------------------------------------------------------------------------- MySQL and MariaDB

MYSQL_MORE = """CREATE TABLE visits (id int unsigned PRIMARY KEY, customer_id bigint unsigned) ENGINE=InnoDB;
CREATE TABLE old_notes (id bigint PRIMARY KEY, customer_id bigint) ENGINE=MyISAM;
CREATE TABLE codes (id bigint PRIMARY KEY, a int, b int, UNIQUE KEY codes_ab (a, b)) ENGINE=InnoDB;
CREATE VIEW open_orders AS SELECT * FROM orders;
INSERT INTO visits VALUES (1, 1), (2, 2);
INSERT INTO old_notes VALUES (1, 1), (2, 2), (3, 777);
INSERT INTO codes VALUES (1, 1, 1);
ANALYZE TABLE customers, orders;
"""


@contextlib.contextmanager
def mysql_server(maria: bool):
    """A throwaway server; yields run(sql, *client options) -> what the client printed."""
    where = Path(os.environ.get("MARIADB_ROOT" if maria else "MYSQL_ROOT", "/"))

    def tool(*names):
        for n in names:
            for d in ("usr/sbin", "usr/bin"):
                if (where / d / n).exists():
                    return str(where / d / n)
        raise SystemExit(f"{names[0]} was not found under {where}")
    usr, me = where / "usr", ["--user=root"] if os.geteuid() == 0 else []
    share = ["--lc-messages-dir=" + str(usr / "share" / "mysql")]
    with tempfile.TemporaryDirectory(prefix="chksrc1-", dir="/tmp") as d:
        base = ["--no-defaults", *me, f"--basedir={usr}", f"--datadir={d}/data"]
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if maria:
            subprocess.run([tool("mariadb-install-db"), *base, "--auth-root-authentication-method=normal", "--skip-test-db"], check=True, timeout=300, **quiet)
            extra = []
        else:
            os.mkdir(f"{d}/data")
            subprocess.run([tool("mysqld"), *base, *share, "--secure-file-priv=", "--initialize-insecure"], check=True, timeout=300, **quiet)
            extra = ["--mysqlx=OFF", "--secure-file-priv="]
        p = subprocess.Popen([tool("mariadbd" if maria else "mysqld"), *base, *share, *extra, f"--socket={d}/s", "--skip-networking",
                              "--innodb-buffer-pool-size=64M"], **quiet)
        client = [tool("mariadb" if maria else "mysql"), "--no-defaults", "-S", f"{d}/s", "-u", "root", "--default-character-set=utf8mb4"]

        def run(sql: str, *opts: str) -> str:
            r = subprocess.run([*client, *(opts or ("-N", "-r")), "-D", "shop"], input=sql, capture_output=True, text=True, timeout=300)
            if r.returncode:
                raise SystemExit(f"the client: {r.stderr}")
            return r.stdout
        try:
            for _ in range(120):
                if subprocess.run([*client, "-e", "CREATE DATABASE IF NOT EXISTS shop CHARACTER SET utf8mb4"], capture_output=True, timeout=60).returncode == 0:
                    break
                time.sleep(0.5)
            yield run
        finally:
            p.terminate()
            p.wait(60)


def live_mysql(maria: bool) -> dict:
    from fabric_backend.check_sources.mysql import MySQL
    q = MySQL().quote
    with mysql_server(maria) as run:
        run("SET foreign_key_checks = 0;\n" + ";\n".join(_create(q, TYPES["mysql"], True, lambda t: " ENGINE=InnoDB") + _insert(q)) + ";\n" + MYSQL_MORE)
        out = _run_all("mysql", run, lambda s: run(s))
        first = MySQL().export_sql()
        out["paste_table.txt"] = run(first, "-t")                        # what the client prints in a terminal
        out["paste_vertical.txt"] = run(first.rstrip().rstrip(";") + "\\G\n", "-t")
        out["paste_batch.txt"] = run(first, "-B")
        facts = "SELECT COUNT(*), SUM(id) FROM orders"
        before = run(facts).strip()
        for part in out["_sql"]:
            run(part["text"])
        out["run.json"] |= {"version": run("SELECT VERSION()").strip(), "orders_before": before, "orders_after": run(facts).strip()}
        out["after.json"] = _tidy(run(first))
    return out


# ------------------------------------------------------------------------------------------- Spark, in place of Databricks

def _catalog(up, types: dict) -> dict[str, tuple[list[str], list[tuple]]]:
    """The shop as the rows of a catalog: tables, columns, and one row per column of each key and link."""
    tabs, cols, keys, links = [], [], [], []
    for name, t in SHOP.items():
        tabs.append((up(name), len(t["rows"])))
        cols += [(up(name), i, up(c), types.get(k, k), "YES" if null else "NO") for i, (c, k, null) in enumerate(t["cols"])]
        for kind, cn, cs in ([("PRIMARY KEY", f"{up(name)}_pk", t["pk"])] if t.get("pk") else []) + [("UNIQUE", up(n), c) for n, c in t.get("uniques", [])]:
            keys += [(up(name), cn, kind, i, up(c)) for i, c in enumerate(cs, 1)]
        for cn, cs, to, tc in t.get("fks", []):
            links += [(up(name), up(cn), i, up(c), up(to), f"{up(to)}_pk", up(x)) for i, (c, x) in enumerate(zip(cs, tc), 1)]
    return {"tables": tabs, "columns": cols, "keys": keys, "links": links}


def live_databricks() -> dict:
    from fabric_backend.check_sources.databricks import Databricks
    from pyspark.sql import SparkSession
    q, low = Databricks().quote, lambda n: n.lower()
    with tempfile.TemporaryDirectory(prefix="chksrc1-", dir="/tmp") as d:
        s = (SparkSession.builder.master("local[2]").config("spark.ui.enabled", "false").config("spark.driver.memory", "1g")
             .config("spark.sql.warehouse.dir", d + "/w").config("spark.driver.host", "127.0.0.1").config("spark.driver.bindAddress", "127.0.0.1")
             .config("spark.sql.shuffle.partitions", "2").config("spark.sql.ansi.enabled", "true").getOrCreate())
        s.sparkContext.setLogLevel("OFF")
        try:
            def run(sql: str) -> str:
                return "\n".join("\t".join("NULL" if v is None else str(v) for v in r) for r in s.sql(sql.strip().rstrip(";")).collect())
            run("CREATE DATABASE shop")
            run("CREATE DATABASE information_schema")
            run("USE shop")
            # Spark's own metastore takes no such table name as Payment's `log" Åäö: it is made with a plain name here
            plain = lambda n: "payment_log" if n == ODD else n
            for sql in _create(q, TYPES["databricks"], False, lambda t: " USING parquet", plain) + _insert(q, plain):
                run(sql)
            c = _catalog(lambda n: plain(n), {"text": "string", "decimal": "decimal(12,2)"})
            cat, here = "spark_catalog", "shop"
            base = lambda n: (cat, here, n)
            tables = {
                "tables": ("table_catalog, table_schema, table_name, table_type", [(cat, here, low(t), "MANAGED") for t, _ in c["tables"]]
                           + [(cat, here, "open_orders", "VIEW"), (cat, "other", "secret_plans", "MANAGED")]),
                "columns": ("table_catalog, table_schema, table_name, ordinal_position, column_name, full_data_type, is_nullable",
                            [(cat, here, low(t), i, n, k, null) for t, i, n, k, null in c["columns"]]
                            + [(cat, here, "open_orders", 0, "id", "bigint", "YES"), (cat, "other", "secret_plans", 0, "id", "bigint", "YES")]),
                "table_constraints": ("constraint_catalog, constraint_schema, constraint_name, table_schema, table_name, constraint_type",
                                      sorted({(*base(low(n)), here, low(t), k) for t, n, k, _, _ in c["keys"]} | {(*base(low(n)), here, low(t), "FOREIGN KEY") for t, n, *_ in c["links"]}
                                             | {(*base("orders_id_check"), here, "orders", "CHECK")})),
                "key_column_usage": ("constraint_catalog, constraint_schema, constraint_name, table_schema, table_name, column_name, ordinal_position, position_in_unique_constraint",
                                     [(*base(low(n)), here, low(t), col, i, None) for t, n, _, i, col in c["keys"]]
                                     + [(*base(low(n)), here, low(t), col, i, i) for t, n, i, col, *_ in c["links"]]),
                "referential_constraints": ("constraint_catalog, constraint_schema, constraint_name, unique_constraint_catalog, unique_constraint_schema, unique_constraint_name",
                                            sorted({(*base(low(n)), *base(low(pk))) for _, n, _, _, _, pk, _ in c["links"]})),
                "row_filters": ("table_catalog, table_schema, table_name, filter_name", [(cat, here, "carts", "only_mine")]),
            }
            for name, (cols, rows) in tables.items():
                typed = ", ".join(f"{x} {'int' if 'position' in x else 'string'}" for x in cols.split(", "))
                run(f"CREATE TABLE information_schema.{name} ({typed}) USING parquet")
                run(f"INSERT INTO information_schema.{name} VALUES " + ", ".join(f"({', '.join(map(_lit, r))})" for r in rows))
            out = _run_all("databricks", run, run)
            for part in out["_sql"]:                                       # Spark's parser reads each statement; nothing is altered
                for stmt in filter(str.strip, part["text"].split(";\n")):
                    s._jsparkSession.sessionState().sqlParser().parsePlan(stmt.strip().rstrip(";"))
            out["run.json"]["version"] = "Apache Spark " + s.version
        finally:
            s.stop()
    return out


# ------------------------------------------------------------------------------------------- DuckDB, in place of Snowflake

SNOWFLAKE_AS_DUCKDB = (("TO_JSON(TO_VARIANT(", "TO_VARCHAR((", 5), ("ARRAY_AGG(ARRAY_CONSTRUCT(", "json_group_array(json_array(", 4),
                       ("ARRAY_CONSTRUCT(", "json_array(", 1), ("INFORMATION_SCHEMA.", "SF_CATALOG.", 5),
                       ("$3", "SF_CATALOG.PRIMARY_KEYS", 2), ("$2", "SF_CATALOG.UNIQUE_KEYS", 2), ("$1", "SF_CATALOG.IMPORTED_KEYS", 2))


def live_snowflake() -> dict:
    import duckdb
    import sqlglot

    from fabric_backend.check_sources.snowflake import Snowflake
    q, up = Snowflake().quote, lambda n: n if n == ODD or n in ("Invoice", "InvoiceLine") else n.upper()      # unquoted names are stored in capitals
    mixed = {c for t in ("Invoice", "InvoiceLine", ODD) for c, _, _ in SHOP[t]["cols"]}
    col = lambda n: n if n in mixed and n != "id" and n != "customer_id" else n.upper()
    name_of = lambda n: up(n) if n in SHOP else col(n)
    db = duckdb.connect()
    db.execute("ATTACH ':memory:' AS \"SHOP\"; CREATE SCHEMA \"SHOP\".\"PUBLIC\"; USE \"SHOP\".\"PUBLIC\"; CREATE SCHEMA SF_CATALOG")
    db.execute("CREATE MACRO TO_VARCHAR(x) AS CAST(x AS VARCHAR); CREATE MACRO CURRENT_VERSION() AS '9.99.0'")
    for sql in _create(q, TYPES["snowflake"], False, up=name_of) + _insert(q, name_of):
        db.execute(sql)
    c = _catalog(name_of, {"text": "TEXT", "decimal": "NUMBER", "bigint": "NUMBER", "int": "NUMBER", "date": "DATE"})
    at = ("SHOP", "PUBLIC")
    make = {
        "TABLES": ("TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE, ROW_COUNT, IS_HYBRID, IS_DYNAMIC, IS_ICEBERG",
                   [("PUBLIC", t, "BASE TABLE", n, "NO", "NO", "NO") for t, n in c["tables"]] + [("PUBLIC", "OPEN_ORDERS", "VIEW", None, "NO", "NO", "NO"),
                                                                                                 ("OTHER", "SECRET_PLANS", "BASE TABLE", 1, "NO", "NO", "NO")]),
        "COLUMNS": ("TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLLATION_NAME",
                    [("PUBLIC", t, i + 1, n, k, null, None) for t, i, n, k, null in c["columns"]] + [("PUBLIC", "OPEN_ORDERS", 1, "ID", "NUMBER", "YES", None)]),
        "TABLE_CONSTRAINTS": ("TABLE_SCHEMA, TABLE_NAME, CONSTRAINT_NAME, RELY", sorted({("PUBLIC", t, n, "NO") for t, n, *_ in c["keys"] + c["links"]})),
        "PRIMARY_KEYS": ("database_name, schema_name, table_name, column_name, key_sequence, constraint_name",
                         [(*at, t, col_, i, n) for t, n, k, i, col_ in c["keys"] if k == "PRIMARY KEY"] + [("SHOP", "OTHER", "SECRET_PLANS", "ID", 1, "x")]),
        "UNIQUE_KEYS": ("database_name, schema_name, table_name, column_name, key_sequence, constraint_name", [(*at, t, col_, i, n) for t, n, k, i, col_ in c["keys"] if k == "UNIQUE"]),
        "IMPORTED_KEYS": ("pk_database_name, pk_schema_name, pk_table_name, pk_column_name, fk_database_name, fk_schema_name, fk_table_name, fk_column_name, key_sequence, fk_name, pk_name",
                          [(*at, to, tc, *at, t, col_, i, n, pk) for t, n, i, col_, to, pk, tc in c["links"]]),
    }
    for name, (cols, rows) in make.items():
        typed = ", ".join(f'"{x}" ' + ("BIGINT" if x.lower() in ("ordinal_position", "key_sequence", "row_count") else "VARCHAR") for x in cols.split(", "))
        db.execute(f"CREATE TABLE SF_CATALOG.{name} ({typed})")
        db.executemany(f"INSERT INTO SF_CATALOG.{name} VALUES ({', '.join('?' * len(rows[0]))})", rows)

    def first(sql: str) -> str:
        body = sql[sql.index("->> SELECT '") + 4:]
        for a, b, times in SNOWFLAKE_AS_DUCKDB:
            if body.count(a) != times:
                raise SystemExit(f"{a} is in the query {body.count(a)} times, not {times}")
            body = body.replace(a, b)
        return db.execute(body).fetchone()[0]

    def run(sql: str) -> str:
        for stmt in sqlglot.transpile(sql, read="snowflake", write="duckdb", error_level=sqlglot.ErrorLevel.RAISE):
            rows = db.execute(stmt).fetchall()
        return "\n".join("\t".join("NULL" if v is None else str(v) for v in r) for r in rows)
    out = _run_all("snowflake", first, run)
    for sql in [p["text"] for p in out["_sql"]]:
        for stmt in sqlglot.parse(sql, read="snowflake", error_level=sqlglot.ErrorLevel.RAISE):
            if stmt is None or isinstance(stmt, sqlglot.exp.Command):
                raise SystemExit("sqlglot does not read a proposed statement")
    out["run.json"]["version"] = f"DuckDB {duckdb.__version__}, SQL translated by sqlglot {sqlglot.__version__}"
    return out


# ------------------------------------------------------------------------------------------- the same for each

def _tidy(cell: str) -> str:
    """The export with its lists in order, one table, column or key per line: a catalog may list them in any order."""
    doc = json.loads(cell)
    for k in ("tables", "columns", "keys", "links"):
        doc["export"][k].sort(key=lambda r: [str(x) for x in r])
    body = doc["export"]
    lists = ",\n".join(f' "{k}": [\n  ' + ",\n  ".join(json.dumps(r, ensure_ascii=False) for r in body[k]) + "\n ]" for k in ("tables", "columns", "keys", "links"))
    head = json.dumps({k: doc[k] for k in ("format", "version", "engine")})[:-1]
    return f'{head}, "export": {{\n "at": {json.dumps(body["at"])}, "n": {json.dumps(body["n"])},\n{lists}\n}}, "end": 1}}\n'


def _run_all(which: str, first, run) -> dict:
    """The three steps as the page does them: both queries, and the queries that list broken rows."""
    from fabric_backend import check_sources as C

    def ask(**a):
        r = C.answer({"database": which, **a})
        if not r["ok"]:
            raise SystemExit(r["says"])
        return r
    sql = C.databases()[which].export_sql()
    export = _tidy(first(sql))
    ids = [c["id"] for c in ask(step="map", text=export)["count"]]
    queries = ask(step="count", text=export, chosen=ids)["queries"]
    counts = "\n".join(run(x["sql"]).strip() for x in queries) + "\n"
    r = ask(step="result", text=export, counts=counts, chosen=ids)
    return {"export.json": export, "counts.txt": counts.replace(" krusgraph-check-1|", "\nkrusgraph-check-1|"), "_sql": r["sql"], "run.json": {
        "first_query": sha(sql), "counting_query": [sha(x["sql"]) for x in queries], "proposed": [sha(x["text"]) for x in r["sql"]],
        "broken_rows": {x["what"]: {"sql": sha(x["sql"]), "rows": sorted(run(x["sql"]).strip().splitlines())} for x in r["look"]}}}


def live(engine: str) -> dict[str, str]:
    got = {"mysql": lambda: live_mysql(False), "mariadb": lambda: live_mysql(True), "databricks": live_databricks, "snowflake": live_snowflake}[engine]()
    got.pop("_sql")
    return {k: v if isinstance(v, str) else json.dumps(v, indent=1, ensure_ascii=False) + "\n" for k, v in got.items()}


def main(argv: list[str]) -> int:
    engines, bad = [a for a in argv if a in ENGINES] or list(ENGINES), 0
    for e in engines:
        got = live(e)
        if "--record" in argv:
            shutil.rmtree(FIX / e, ignore_errors=True)
            (FIX / e).mkdir(parents=True)
            for name, text in got.items():
                (FIX / e / name).write_text(text, encoding="utf-8")
        version = json.loads(got["run.json"])["version"]

        def same(text: str) -> str:
            return text.replace(version, "")
        off = [n for n, t in got.items() if not n.startswith("paste") and same(t) != same((FIX / e / n).read_text(encoding="utf-8"))]
        print(f"{e}: " + ("differs from the recording: " + ", ".join(off) if off else f"as recorded, on {version}"))
        bad |= bool(off)
    return bad


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
