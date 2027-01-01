"""Databricks on /check (round CHKSRC1): the catalog query for Unity Catalog, and what Databricks does with keys.

Read on docs.databricks.com 2027-01-01: sql/language-manual/information-schema/{tables, columns, table_constraints,
key_column_usage, referential_constraints, row_filters}, sql-ref-syntax-ddl-alter-table-add-constraint, sql-ref-names,
sql-ref-ansi-compliance, tables/constraints. The query reads the information_schema of the catalog that is chosen.
hive_metastore has none, and no keys either.

    PRIMARY KEY, FOREIGN KEY, UNIQUE   informational: written down, never enforced
    NOT NULL                           enforced, and needed on every column of a primary key
"""
from __future__ import annotations

import re

from .flow import FORMAT, Database

_FAMILY = {**dict.fromkeys(("tinyint", "byte", "smallint", "short", "int", "integer", "bigint", "long", "decimal", "dec", "numeric", "float", "real", "double"), "number"),
           **dict.fromkeys(("string", "varchar", "char"), "text"), **dict.fromkeys(("date", "timestamp", "timestamp_ntz", "timestamp_ltz"), "date"),
           "boolean": "boolean", "binary": "binary"}
_COLLATE = re.compile(r"\s+COLLATE\s+(\S+)\s*$", re.I)
_ALTER = ("managed", "external")        # the table types that take ALTER TABLE ... ADD CONSTRAINT here

EXPORT = """-- Krusgraph: the names of your tables and columns, and their keys. No rows.
-- Choose a catalog and a schema first. This is one SELECT, so it changes nothing.
SELECT concat('{"format":"%s","version":1,"engine":"databricks","export":{"at":',
  to_json(array(version(), current_catalog(), current_schema())),
  ',"n":[', (SELECT CAST(count(*) AS STRING) FROM information_schema.tables WHERE table_schema = current_schema()),
  ',', (SELECT CAST(count(*) AS STRING) FROM information_schema.columns WHERE table_schema = current_schema()),
  ',', (SELECT CAST(count(*) AS STRING) FROM information_schema.table_constraints c
      JOIN information_schema.key_column_usage k ON k.constraint_schema = c.constraint_schema AND k.constraint_name = c.constraint_name
      WHERE c.table_schema = current_schema() AND c.constraint_type IN ('PRIMARY KEY', 'UNIQUE')),
  ',', (SELECT CAST(count(*) AS STRING) FROM information_schema.table_constraints c
      JOIN information_schema.key_column_usage k ON k.constraint_schema = c.constraint_schema AND k.constraint_name = c.constraint_name
      WHERE c.table_schema = current_schema() AND c.constraint_type = 'FOREIGN KEY'),
  '],"tables":', (SELECT to_json(collect_list(array(t.table_name, t.table_type, '',
      concat(lower(t.table_type), CASE WHEN f.table_name IS NULL THEN '' ELSE ',row filter' END))))
    FROM information_schema.tables t
    LEFT JOIN (SELECT DISTINCT table_name FROM information_schema.row_filters WHERE table_schema = current_schema()) f ON f.table_name = t.table_name
    WHERE t.table_schema = current_schema()),
  ',"columns":', (SELECT to_json(collect_list(array(table_name, CAST(ordinal_position AS STRING), column_name, full_data_type, is_nullable, '')))
    FROM information_schema.columns WHERE table_schema = current_schema()),
  ',"keys":', (SELECT to_json(collect_list(array(k.table_name, k.constraint_name, c.constraint_type, CAST(k.ordinal_position AS STRING), k.column_name, '')))
    FROM information_schema.table_constraints c
    JOIN information_schema.key_column_usage k ON k.constraint_schema = c.constraint_schema AND k.constraint_name = c.constraint_name
    WHERE c.table_schema = current_schema() AND c.constraint_type IN ('PRIMARY KEY', 'UNIQUE')),
  ',"links":', (SELECT to_json(collect_list(array(k.table_name, k.constraint_name, CAST(k.ordinal_position AS STRING), k.column_name,
      CASE WHEN r.unique_constraint_catalog = current_catalog() THEN r.unique_constraint_schema
           ELSE concat(r.unique_constraint_catalog, '.', r.unique_constraint_schema) END, p.table_name, p.column_name)))
    FROM information_schema.table_constraints c
    JOIN information_schema.key_column_usage k ON k.constraint_schema = c.constraint_schema AND k.constraint_name = c.constraint_name
    LEFT JOIN information_schema.referential_constraints r ON r.constraint_schema = c.constraint_schema AND r.constraint_name = c.constraint_name
    LEFT JOIN information_schema.key_column_usage p ON p.constraint_catalog = r.unique_constraint_catalog
      AND p.constraint_schema = r.unique_constraint_schema AND p.constraint_name = r.unique_constraint_name
      AND p.ordinal_position = k.position_in_unique_constraint
    WHERE c.table_schema = current_schema() AND c.constraint_type = 'FOREIGN KEY'),
  '},"end":1}') AS krusgraph_export;
""" % FORMAT


class Databricks(Database):
    id, label = "databricks", "Databricks"
    bad_name = re.compile(r"\{\{|\$\{")
    choose = "Choose a catalog and a schema above the query, then run it again. The old hive_metastore has no list of tables this query can read: choose a catalog in Unity Catalog."
    copy_hint = "Copy the whole cell, or download the result as CSV and paste what the file holds."
    mixed = "Databricks would turn one into the other, and stop at the first value that is not a number or a date"
    errors = (
        (re.compile(r"hive_metastore|(?:SCHEMA|TABLE_OR_VIEW|CATALOG)_NOT_FOUND[\s\S]*information_schema|information_schema[\s\S]*(?:not found|cannot be found)", re.I),
         "The catalog that was chosen has no information_schema. The old hive_metastore has none, and keeps no keys: this check reads tables in Unity Catalog. "
         "Choose another catalog above the query and run it again."),
        (re.compile(r"INSUFFICIENT_PERMISSIONS|PERMISSION_DENIED", re.I), "You may not read one of the tables. Untick it, or ask for the SELECT right on it."),
    )
    key_words = ("Databricks writes the key down and does not enforce it: it tells people and tools how the tables connect, and new rows can still "
                 "break it. NOT NULL is different: Databricks refuses rows without a value from then on.")
    link_words = "The links are written down in the same way, and not enforced."

    def quote(self, name: str) -> str:
        return "`" + name.replace("`", "``") + "`"

    def export_sql(self) -> str:
        return EXPORT

    def text(self, number: str) -> str:
        return f"CAST({number} AS STRING)"

    def kind(self, raw: str, flags: list[str]) -> str | None:
        return {"VIEW": "view", "MATERIALIZED_VIEW": "view", "METRIC_VIEW": "view", "FOREIGN": "foreign"}.get(raw, "table")

    def family(self, raw: str) -> str | None:
        return _FAMILY.get(re.split(r"[( <]", raw.strip().lower(), maxsplit=1)[0])

    def collation(self, column: dict) -> str:
        found = _COLLATE.search(column["data_type"])
        return found.group(1).upper() if found else "UTF8_BINARY" if self.family(column["data_type"]) == "text" else ""

    def _plain_tables(self, r, x) -> str | None:
        for n in x.tables:
            raw = (r.m.table(n).raw_type or "").lower()
            if raw not in _ALTER:
                return f"{n} is a {raw.replace('_', ' ')}: its keys are set where it is made, not added afterwards"
        return None

    def no_key(self, r, x) -> str | None:
        return self._plain_tables(r, x) or ("the table has another primary key already" if r.m.table(x.table).primary_key else None)

    def add_key(self, r, x, name: str) -> str:
        need = [c for c in x.columns if r.raw(x.table, c)["nullable"]]
        return "".join(f"ALTER TABLE {self.table(r.m, x.table)} ALTER COLUMN {self.quote(c)} SET NOT NULL;\n" for c in need) + super().add_key(r, x, name)

    def no_link(self, r, x) -> str | None:
        for a, b in zip(x.columns, x.target_columns):
            s, t = r.raw(x.table, a)["data_type"], r.raw(x.target, b)["data_type"]
            if s.lower() != t.lower():
                return f"{a} is {s.lower()} and {b} is {t.lower()}: a foreign key needs the same type on both sides. Change the type first"
        return self._plain_tables(r, x)
