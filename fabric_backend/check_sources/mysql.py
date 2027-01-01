"""MySQL and MariaDB on /check (round CHKSRC1): one catalog query for both, and what each does with keys.

The query runs on MySQL 5.7.22 or later and MariaDB 10.5 or later (JSON_ARRAYAGG). It reads information_schema of the
database that is chosen: TABLES, COLUMNS, STATISTICS for the keys (a unique index is a key whether or not it was
declared as a constraint; an index on an expression has no column name) and KEY_COLUMN_USAGE for the links.

    PRIMARY KEY and UNIQUE   enforced, in every storage engine
    FOREIGN KEY              InnoDB enforces it for rows that are written. Rows loaded while foreign_key_checks is 0, as a
                             dump is, are never looked at afterwards: so a declared link is counted, not taken for granted
    MyISAM, Aria             a FOREIGN KEY clause is read and forgotten: there is nothing of it in the catalog
"""
from __future__ import annotations

import re

from .flow import FORMAT, Database

_NUMBER = frozenset(("tinyint", "smallint", "mediumint", "int", "bigint", "decimal", "float", "double", "year"))
_TEXT = frozenset(("char", "varchar", "tinytext", "text", "mediumtext", "longtext"))
_LONG = frozenset(("tinytext", "text", "mediumtext", "longtext"))
_SAME = {"date": "date", "datetime": "date", "timestamp": "date", "time": "time", "binary": "binary", "varbinary": "binary", "bit": "bit",
         "uuid": "uuid", "inet4": "inet4", "inet6": "inet6"}
_ELSEWHERE = frozenset(("federated", "connect", "spider", "s3", "oqgraph"))      # MariaDB's and MySQL's engines for rows kept elsewhere

EXPORT = """-- Krusgraph: the names of your tables and columns, and their keys. No rows.
-- Choose your database first. This is one SELECT, so it changes nothing.
SELECT CONCAT('{"format":"%s","version":1,"engine":"mysql","export":{"at":', JSON_ARRAY(VERSION(), NULL, DATABASE()),
  ',"n":[', (SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()),
  ',', (SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()),
  ',', (SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() AND NON_UNIQUE = 0),
  ',', (SELECT COUNT(*) FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL),
  '],"tables":', COALESCE((SELECT JSON_ARRAYAGG(JSON_ARRAY(TABLE_NAME, TABLE_TYPE, TABLE_ROWS,
      CONCAT(COALESCE(ENGINE, ''), CASE WHEN CREATE_OPTIONS LIKE '%%partitioned%%' THEN ',partitioned' ELSE '' END)))
    FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()), '[]'),
  ',"columns":', COALESCE((SELECT JSON_ARRAYAGG(JSON_ARRAY(TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME,
      CONCAT(DATA_TYPE, CASE WHEN DATA_TYPE = 'decimal' THEN CONCAT('(', NUMERIC_PRECISION, ',', NUMERIC_SCALE, ')') ELSE '' END,
        CASE WHEN DATA_TYPE NOT IN ('enum', 'set') AND COLUMN_TYPE LIKE '%%unsigned%%' THEN ' unsigned' ELSE '' END),
      IS_NULLABLE, COLLATION_NAME))
    FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()), '[]'),
  ',"keys":', COALESCE((SELECT JSON_ARRAYAGG(JSON_ARRAY(TABLE_NAME, INDEX_NAME,
      CASE WHEN INDEX_NAME = 'PRIMARY' THEN 'PRIMARY KEY' ELSE 'UNIQUE' END, SEQ_IN_INDEX, COLUMN_NAME,
      CASE WHEN SUB_PART IS NULL THEN '' ELSE 'prefix' END))
    FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE() AND NON_UNIQUE = 0), '[]'),
  ',"links":', COALESCE((SELECT JSON_ARRAYAGG(JSON_ARRAY(TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION, COLUMN_NAME,
      REFERENCED_TABLE_SCHEMA, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME))
    FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME IS NOT NULL), '[]'),
  '},"end":1}') AS krusgraph_export;
""" % FORMAT


def _base(raw: str) -> str:
    return re.split(r"[( ]", raw.strip().lower(), maxsplit=1)[0]


class MySQL(Database):
    id, label = "mysql", "MySQL or MariaDB"
    name_bytes = 64
    choose = "Choose your database first: run USE and its name, or click it in the list at the side. Then run the query again."
    copy_hint = ("Copy the whole cell: in MySQL Workbench, right-click it and choose Copy Field (unquoted); in phpMyAdmin, open Extra options, "
                 "choose Full texts and run it again; in the mysql client, take everything it printed.")
    mixed = "MySQL would turn one into the other and count wrong without saying so"
    errors = (
        (re.compile(r"\b1046\b|No database selected", re.I), "No database was chosen when the query ran. " + choose),
        (re.compile(r"\b3024\b|maximum statement execution time", re.I),
         "MySQL stopped the query after five minutes, so nothing was counted. Tick fewer keys and links, or the small tables first."),
        (re.compile(r"JSON_ARRAY(?:AGG)?\b", re.I), "Your server does not know JSON_ARRAYAGG. The query needs MySQL 5.7.22 or MariaDB 10.5, or later."),
        (re.compile(r"\b1142\b|command denied|\b1044\b|access denied", re.I),
         "Your user may not read one of the tables. Untick it, or ask for the SELECT right on it."),
    )
    key_words = ("MySQL enforces a key from the moment it is added. Adding one can rebuild the table and block writes meanwhile, "
                 "so run it when the table is not busy, and on a copy first.")
    link_words = ("MySQL looks at the old rows when the link is added, and refuses it if one points at nothing. From then on it refuses such rows, "
                  "and it refuses to delete a row that others point at. Read each line before you run it.")

    def called(self, r) -> str:
        return "MariaDB" if "mariadb" in r.server.lower() else "MySQL"

    def select(self, r) -> str:
        return "SELECT" if self.called(r) == "MariaDB" else "SELECT /*+ MAX_EXECUTION_TIME(300000) */"

    def quote(self, name: str) -> str:
        return "`" + name.replace("`", "``") + "`"

    def export_sql(self) -> str:
        return EXPORT

    def text(self, number: str) -> str:
        return f"CAST({number} AS CHAR)"

    def kind(self, raw: str, flags: list[str]) -> str | None:
        if "VIEW" in raw:
            return "view"
        if raw not in ("BASE TABLE", "SYSTEM VERSIONED"):                  # MariaDB's SEQUENCE
            return None
        return "foreign" if _engine(flags) in _ELSEWHERE else "table"

    def family(self, raw: str) -> str | None:
        b = _base(raw)
        return "number" if b in _NUMBER else "text" if b in _TEXT else _SAME.get(b)

    def enforces(self, kind: str, flags: list[str]) -> tuple[bool, str]:
        return (False, "old rows not checked") if kind == "FOREIGN KEY" else (True, "enforced")

    def no_key(self, r, x) -> str | None:
        t = r.m.table(x.table)
        if t.primary_key:
            return "the table has another primary key already"
        if long := [c for c in x.columns if _base(r.raw(x.table, c)["data_type"]) in _LONG]:
            return f"{long[0]} is a long text, which cannot be a key as a whole"
        return None

    def add_key(self, r, x, name: str) -> str:
        return f"ALTER TABLE {self.table(r.m, x.table)}\n  ADD PRIMARY KEY ({self.cols(x.columns)});"

    def no_link(self, r, x) -> str | None:
        for n in x.tables:
            flags = r.m.table(n).flags
            if _engine(flags) != "innodb":
                return f"{n} is stored with {flags[0] if flags else 'another engine'}, which keeps no foreign keys; only InnoDB does"
            if "partitioned" in flags:
                return f"{n} is partitioned, and a partitioned table cannot have or take a foreign key"
        for a, b in zip(x.columns, x.target_columns):
            s, t = r.raw(x.table, a)["data_type"], r.raw(x.target, b)["data_type"]
            if _base(s) in _LONG or _base(t) in _LONG:
                return f"{a if _base(s) in _LONG else b} is a long text, which cannot be in a foreign key"
            if s != t and not {_base(s), _base(t)} <= {"char", "varchar"} and not {_base(s), _base(t)} <= {"binary", "varbinary"}:
                return f"{a} is {s} and {b} is {t}: a foreign key needs the same type on both sides. Change the type first"
        return None


def _engine(flags: list[str]) -> str:
    return flags[0].lower() if flags else ""
