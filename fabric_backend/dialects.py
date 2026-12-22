"""SQL dialects for the queries the engine writes itself: the counting queries of validate_plan and
suggest_relationships, the sample of sample_rows and the join of join_path.

The engine writes each of those through a `Dialect`, so one plan gives the same check on every platform. The platform
adapter that runs the SQL (fabric_backend/platforms/) says which dialect its connection speaks, as `execute.dialect`;
a connection without one speaks T-SQL, which is what every answer was written in before there were adapters.

- TSQL: the Fabric SQL analytics endpoint, a Fabric warehouse or SQL database, SQL Server. `[name]`, COUNT_BIG,
  SELECT TOP (n).
- SQLite (the local demo's database) reads the T-SQL through `sqlite_sql`: COUNT_BIG becomes COUNT, TOP (n) becomes
  LIMIT n, and SQLite accepts the brackets as they are.
- DATABRICKS: Databricks SQL on a SQL warehouse (platforms/databricks.py). Backticks, COUNT, LIMIT n, length() for the
  size of a binary value, and three-part names `catalog`.`schema`.`table` (the connection binds the catalog). The
  documentation each piece rests on is cited where DATABRICKS is defined.
- SNOWFLAKE: Snowflake SQL through the SQL API (platforms/snowflake.py, round PLAT1, Draft only). Double quotes, COUNT,
  LIMIT n, three-part names "database"."schema"."table", CREATE OR REPLACE VIEW ... COMMENT = '...'. Cited where
  SNOWFLAKE is defined.

Pure string building; nothing here runs a query.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Dialect:
    name: str
    open_quote: str
    close_quote: str
    count: str                     # the aggregate that counts rows without overflowing (COUNT_BIG on SQL Server)
    limit_style: str               # "top": SELECT TOP (n) …; "limit": SELECT … LIMIT n
    byte_length: str = "DATALENGTH"  # the size of a binary value in bytes
    create_view: str = "CREATE OR ALTER VIEW"
    comments: bool = False         # whether CREATE VIEW takes COMMENT '<text>' after the name
    comment_equals: bool = False   # COMMENT = '<text>' (Snowflake) instead of COMMENT '<text>' (Databricks)
    catalog: str | None = None     # three-part names catalog.schema.table when set

    def quote(self, name: str) -> str:
        """Quote an identifier: the closing quote inside a name is doubled."""
        return self.open_quote + str(name).replace(self.close_quote, self.close_quote * 2) + self.close_quote

    def table(self, schema: str, table: str) -> str:
        if "+" in str(schema) and "." in str(table):        # SM5: a plan over several schemas keys tables schema.table
            schema, table = str(table).split(".", 1)
        elif "+" in str(schema):                            # MLA: the creating tools' plan names it sap_KNA1 (flatten)
            from .multi_schema import unflat
            schema, table = unflat(schema, table)
        parts = ([self.catalog] if self.catalog else []) + [schema, table]
        return ".".join(self.quote(p) for p in parts)

    def schema(self, schema: str) -> str:
        return ".".join(self.quote(p) for p in ([self.catalog] if self.catalog else []) + [schema])

    def literal(self, text: str) -> str:
        """A string literal for comments: single quotes inside become a typographic apostrophe and backslashes go, so the
        literal never depends on a platform's escaping rules."""
        return "'" + str(text).replace("\\", "").replace("'", "’") + "'"

    def view_comment(self, text: str) -> str:
        if not (self.comments and text):
            return ""
        return f" COMMENT {'= ' if self.comment_equals else ''}{self.literal(text)}"

    def select(self, columns: str, rest: str, n: int | None = None, distinct: bool = False) -> str:
        """SELECT [DISTINCT] <columns> <rest>, limited to n rows in this dialect's syntax (T-SQL: SELECT DISTINCT TOP (n))."""
        d = "DISTINCT " if distinct else ""
        if n is None:
            return f"SELECT {d}{columns}{rest}"
        if self.limit_style == "top":
            return f"SELECT {d}TOP ({int(n)}) {columns}{rest}"
        return f"SELECT {d}{columns}{rest}\nLIMIT {int(n)}" if "\n" in rest else f"SELECT {d}{columns}{rest} LIMIT {int(n)}"

    def with_catalog(self, catalog: str | None) -> "Dialect":
        return replace(self, catalog=catalog or None)


TSQL = Dialect("tsql", "[", "]", "COUNT_BIG", "top")

# Databricks SQL, read 26 October 2026 (docs.databricks.com, sql/language-manual/...):
# - sql-ref-identifiers: delimited identifiers are enclosed in backticks; a backtick inside one is written twice.
# - functions/count: count(*) returns a BIGINT, so COUNT needs no 64-bit variant.
# - sql-ref-syntax-qry-select-limit: SELECT ... LIMIT n.
# - functions/length: length(expr) is the number of bytes of a BINARY value.
# - Unity Catalog addresses a table as catalog.schema.table (data-governance/unity-catalog).
# - sql-ref-syntax-ddl-create-view: CREATE OR REPLACE VIEW name [COMMENT view_comment] AS query.
DATABRICKS = Dialect("databricks", "`", "`", "COUNT", "limit", byte_length="length", create_view="CREATE OR REPLACE VIEW", comments=True)

# Snowflake SQL, from Snowflake's SQL reference as known on 22 December 2026 (docs.snowflake.com could not be opened from
# the environment this was written in; docs/SNOWFLAKE.md lists what is not confirmed):
# - identifier-syntax: a double-quoted identifier keeps its case; a double quote inside one is written twice. Unquoted
#   identifiers are stored in upper case, so the adapter always quotes the names exactly as INFORMATION_SCHEMA spells them.
# - functions/count: COUNT returns a NUMBER(18,0) wide enough for any table, so no 64-bit variant is needed.
# - constructs/limit: SELECT ... LIMIT n.
# - functions/length: LENGTH of a BINARY value is its number of bytes.
# - a table is database.schema.table.
# - sql/create-view: CREATE [ OR REPLACE ] VIEW <name> [ COMMENT = '<string_literal>' ] AS <select>.
SNOWFLAKE = Dialect("snowflake", '"', '"', "COUNT", "limit", byte_length="LENGTH", create_view="CREATE OR REPLACE VIEW", comments=True,
                    comment_equals=True)


def of(execute) -> Dialect:
    """The dialect a connection speaks: `execute.dialect`, or T-SQL for a plain callable."""
    d = getattr(execute, "dialect", None)
    return d if isinstance(d, Dialect) else TSQL


_TOP = re.compile(r"SELECT(\s+DISTINCT)?\s+TOP\s*\(?\s*(\d+)\s*\)?\s+", re.I)


def sqlite_sql(sql: str) -> str:
    """The engine's T-SQL for SQLite: COUNT instead of COUNT_BIG and LIMIT instead of TOP, for the statement itself and
    for a `SELECT [DISTINCT] TOP (n)` inside parentheses (the sampled inclusion check of R5): LIMIT goes where that
    SELECT ends, at the closing parenthesis or the end of the text."""
    sql = sql.replace("COUNT_BIG(", "COUNT(")
    while (m := _TOP.search(sql)) is not None:
        depth, end = 0, len(sql)
        for i in range(m.end(), len(sql)):
            if sql[i] == "(":
                depth += 1
            elif sql[i] == ")":
                if depth == 0:
                    end = i
                    break
                depth -= 1
        sql = sql[:m.start()] + "SELECT " + ("DISTINCT " if m.group(1) else "") + sql[m.end():end] + f"\nLIMIT {int(m.group(2))}" + sql[end:]
    return sql
