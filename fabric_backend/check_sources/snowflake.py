"""Snowflake on /check (round CHKSRC1): the catalog query, and what Snowflake does with keys.

The columns of a key are in no view of INFORMATION_SCHEMA: SHOW PRIMARY KEYS, SHOW UNIQUE KEYS and SHOW IMPORTED KEYS list
them, and the pipe operator ->> hands each result to the SELECT that follows, so the person runs one statement. Read on
docs.snowflake.com 2027-01-01: sql-reference/sql/show-primary-keys, operators-flow, info-schema/tables, info-schema/columns,
info-schema/table_constraints, constraints-overview, user-guide/join-elimination. The output columns of SHOW UNIQUE KEYS
and SHOW IMPORTED KEYS are as Snowflake's own snowflake-sqlalchemy 2.1.0 (Apache-2.0) reads them.

    PRIMARY KEY, UNIQUE, FOREIGN KEY   written down and not enforced in a standard table; enforced in a hybrid table
    RELY                               the optimizer trusts the key: when it does not hold, answers can be wrong
"""
from __future__ import annotations

import re

from .flow import FORMAT, Database

_FAMILY = {**dict.fromkeys(("number", "decimal", "numeric", "int", "integer", "bigint", "smallint", "tinyint", "byteint", "float", "double", "real", "decfloat"), "number"),
           **dict.fromkeys(("text", "varchar", "char", "character", "string"), "text"),
           **dict.fromkeys(("date", "datetime", "timestamp", "timestamp_ntz", "timestamp_ltz", "timestamp_tz"), "date"),
           "time": "time", "boolean": "boolean", "binary": "binary", "varbinary": "binary", "uuid": "uuid"}

EXPORT = """-- Krusgraph: the names of your tables and columns, and their keys. No rows.
-- Choose a database and a schema first. It lists and reads names only, so it changes nothing.
SHOW PRIMARY KEYS IN SCHEMA
->> SHOW UNIQUE KEYS IN SCHEMA
->> SHOW IMPORTED KEYS IN SCHEMA
->> SELECT '{"format":"%s","version":1,"engine":"snowflake","export":{"at":'
  || TO_JSON(TO_VARIANT(ARRAY_CONSTRUCT(CURRENT_VERSION(), CURRENT_DATABASE(), CURRENT_SCHEMA())))
  || ',"n":[' || (SELECT TO_VARCHAR(COUNT(*)) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = CURRENT_SCHEMA())
  || ',' || (SELECT TO_VARCHAR(COUNT(*)) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = CURRENT_SCHEMA())
  || ',' || (SELECT TO_VARCHAR(COUNT(*)) FROM (SELECT "table_name" FROM $3 WHERE "schema_name" = CURRENT_SCHEMA()
      UNION ALL SELECT "table_name" FROM $2 WHERE "schema_name" = CURRENT_SCHEMA()) k)
  || ',' || (SELECT TO_VARCHAR(COUNT(*)) FROM $1 WHERE "fk_schema_name" = CURRENT_SCHEMA())
  || '],"tables":' || (SELECT TO_JSON(TO_VARIANT(ARRAY_AGG(ARRAY_CONSTRUCT(TABLE_NAME, TABLE_TYPE, ROW_COUNT,
      CASE WHEN IS_HYBRID = 'YES' THEN 'hybrid' WHEN IS_DYNAMIC = 'YES' THEN 'dynamic' WHEN IS_ICEBERG = 'YES' THEN 'iceberg' ELSE '' END))))
    FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = CURRENT_SCHEMA())
  || ',"columns":' || (SELECT TO_JSON(TO_VARIANT(ARRAY_AGG(ARRAY_CONSTRUCT(TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLLATION_NAME))))
    FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = CURRENT_SCHEMA())
  || ',"keys":' || (SELECT TO_JSON(TO_VARIANT(ARRAY_AGG(ARRAY_CONSTRUCT(k.t, k.n, k.y, k.p, k.c, CASE WHEN r.RELY = 'YES' THEN 'rely' ELSE '' END))))
    FROM (SELECT "table_name" AS t, "constraint_name" AS n, 'PRIMARY KEY' AS y, "key_sequence" AS p, "column_name" AS c FROM $3
           WHERE "schema_name" = CURRENT_SCHEMA()
          UNION ALL SELECT "table_name", "constraint_name", 'UNIQUE', "key_sequence", "column_name" FROM $2
           WHERE "schema_name" = CURRENT_SCHEMA()) k
    LEFT JOIN (SELECT DISTINCT TABLE_NAME, CONSTRAINT_NAME, RELY FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA = CURRENT_SCHEMA()) r
      ON r.TABLE_NAME = k.t AND r.CONSTRAINT_NAME = k.n)
  || ',"links":' || (SELECT TO_JSON(TO_VARIANT(ARRAY_AGG(ARRAY_CONSTRUCT("fk_table_name", "fk_name", "key_sequence", "fk_column_name",
      CASE WHEN "pk_database_name" = CURRENT_DATABASE() THEN "pk_schema_name" ELSE "pk_database_name" || '.' || "pk_schema_name" END,
      "pk_table_name", "pk_column_name"))))
    FROM $1 WHERE "fk_schema_name" = CURRENT_SCHEMA())
  || '},"end":1}' AS "krusgraph_export";
""" % FORMAT


class Snowflake(Database):
    id, label = "snowflake", "Snowflake"
    show_limit = 10_000
    choose = "Choose a database and a schema above the query, and a role that may see the tables. Then run it again."
    copy_hint = "Copy the whole cell: click it in the result and copy it from the panel that shows it, or download the result as CSV and paste what the file holds."
    mixed = "Snowflake would turn one into the other, and stop at the first value that is not a number or a date"
    errors = (
        (re.compile(r"no active warehouse|\b000606\b", re.I), "No warehouse was chosen when the query ran. Choose one above the query and run it again."),
        (re.compile(r"does not exist or not authorized|cannot perform (?:select|operation|show)|\b0?02003\b|\b090105\b", re.I),
         "Snowflake did not find the tables with the role, database and schema that were chosen. " + choose),
    )
    key_words = ("Snowflake writes the key down and does not enforce it in a standard table: it tells people and tools how the tables connect, "
                 "and new rows can still break it. Do not add RELY before you are sure it will keep holding.")
    link_words = "The links are written down in the same way, and not enforced in a standard table."

    def quote(self, name: str) -> str:
        return '"' + name.replace('"', '""') + '"'

    def export_sql(self) -> str:
        return EXPORT

    def text(self, number: str) -> str:
        return f"TO_VARCHAR({number})"

    def kind(self, raw: str, flags: list[str]) -> str | None:
        if raw in ("VIEW", "MATERIALIZED VIEW"):
            return "view"
        return None if raw == "EVENT TABLE" else "external" if raw == "EXTERNAL TABLE" else "table"

    def family(self, raw: str) -> str | None:
        return _FAMILY.get(re.split(r"[( ]", raw.strip().lower(), maxsplit=1)[0])

    def enforces(self, kind: str, flags: list[str]) -> tuple[bool, str]:
        return (True, "enforced") if "hybrid" in flags else (False, "not enforced")

    def _plain_tables(self, r, x) -> str | None:
        for n in x.tables:
            t = r.m.table(n)
            what = "an external table" if t.kind == "external" else next((f"{w} table" for f, w in (
                ("hybrid", "a hybrid"), ("dynamic", "a dynamic"), ("iceberg", "an Iceberg")) if f in t.flags), None)
            if what:
                return f"{n} is {what}, which takes keys by other rules: see Snowflake's page on constraints"
        return None

    def no_key(self, r, x) -> str | None:
        return self._plain_tables(r, x) or ("the table has another primary key already" if r.m.table(x.table).primary_key else None)

    def no_link(self, r, x) -> str | None:
        return self._plain_tables(r, x)

    def partial(self, r, rows: dict[str, int]) -> dict[str, str]:
        out = {}
        for name, n in rows.items():
            has = r.m.table(name).row_count
            if has is not None and n < has:
                out[name] = (f"{name}: the query saw {n} of the {has} rows that Snowflake says the table had when the first query ran. A row access "
                             "policy can hide rows from your role, or rows were deleted in between. Count with a role that sees every row.")
        return out

    def findings(self, r, broken: list) -> list[str]:
        out = []
        for x in broken:
            cols = sorted(c.lower() for c in x.columns)
            if x.kind == "key" and any(c["flag"] == "rely" and c["table"] == x.table and sorted(k.lower() for k in c["columns"]) == cols for c in r.m.constraints):
                out.append(f"{x.name} is declared with RELY and does not hold. Snowflake trusts such a key when it plans a query, so answers can be wrong. "
                           "Set it to NORELY until the rows are mended.")
        return out
