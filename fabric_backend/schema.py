"""Read what tables and columns exist, from whichever side of Fabric you are on.

Three ways in, one `Schema` out:

- `Schema.from_information_schema(columns, keys)` — rows you got yourself from the SQL analytics
  endpoint or a warehouse (`INFORMATION_SCHEMA.COLUMNS`, optionally key constraints). Pure Python,
  this is what the tests use.
- `Schema.from_sql(execute)` — give it any callable that runs SQL and returns rows (pyodbc cursor,
  `spark.sql(...).collect`, a Fabric SQL database connection); it runs the two INFORMATION_SCHEMA
  queries for you.
- `Schema.from_spark(spark, lakehouse_schema)` — inside a Fabric notebook attached to a lakehouse,
  with no SQL connection at all.

Nothing here infers anything. Keys and relationships are `infer.py`'s job.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .refused_names import leave_out

# change columns a landing adds: open mirroring's __rowMarker__; a Datasphere replication flow's __operation_type,
# __sequence_number and __timestamp (docs/SAP-CDS.md; CDS2 added __OPERATION_TYPE)
TECH_COLS = {"__SEQUENCE_NUMBER", "__TIMESTAMP", "__ROWMARKER__", "__OPERATION_TYPE"}

# INFORMATION_SCHEMA is the same on the Fabric SQL endpoint, SQL Server, Snowflake and Databricks (Unity Catalog);
# the schema comparison is case-insensitive because Snowflake upper-cases unquoted names.
COLUMNS_SQL = """
SELECT TABLE_SCHEMA, TABLE_NAME, COLUMN_NAME, DATA_TYPE, ORDINAL_POSITION
FROM INFORMATION_SCHEMA.COLUMNS
WHERE UPPER(TABLE_SCHEMA) = UPPER('{schema}')
ORDER BY TABLE_NAME, ORDINAL_POSITION
"""

# Warehouse / SQL database / SQL Server / Databricks Unity Catalog; a lakehouse SQL endpoint has no constraints and
# Snowflake has no KEY_COLUMN_USAGE view, so a failing query here just means "no declared keys" (from_sql catches it).
# Constraint names are unique per schema, not per database (SQL Server: two schemas may both have PK_orders), so every
# join carries the constraint schema; a foreign key to a table in another schema comes back with REF_SCHEMA set.
KEYS_SQL = """
SELECT tc.TABLE_NAME, tc.CONSTRAINT_TYPE, kcu.COLUMN_NAME, kcu.ORDINAL_POSITION,
       tc.CONSTRAINT_NAME, ref.TABLE_NAME AS REF_TABLE, refcol.COLUMN_NAME AS REF_COLUMN, ref.TABLE_SCHEMA AS REF_SCHEMA
FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
       ON kcu.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA AND kcu.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
LEFT JOIN INFORMATION_SCHEMA.REFERENTIAL_CONSTRAINTS rc
       ON rc.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA AND rc.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
LEFT JOIN INFORMATION_SCHEMA.TABLE_CONSTRAINTS ref
       ON ref.CONSTRAINT_SCHEMA = rc.UNIQUE_CONSTRAINT_SCHEMA AND ref.CONSTRAINT_NAME = rc.UNIQUE_CONSTRAINT_NAME
LEFT JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE refcol
       ON refcol.CONSTRAINT_SCHEMA = rc.UNIQUE_CONSTRAINT_SCHEMA AND refcol.CONSTRAINT_NAME = rc.UNIQUE_CONSTRAINT_NAME
      AND refcol.ORDINAL_POSITION = kcu.ORDINAL_POSITION
WHERE UPPER(tc.TABLE_SCHEMA) = UPPER('{schema}') AND tc.CONSTRAINT_TYPE IN ('PRIMARY KEY', 'FOREIGN KEY')
ORDER BY tc.TABLE_NAME, tc.CONSTRAINT_NAME, kcu.ORDINAL_POSITION
"""


class SchemaAmbiguous(ValueError):
    """n175: the schema name matches two or more schemas that differ only by case ("Shop" and "shop"); the caller says which."""

    def __init__(self, asked: str, names: list[str]):
        self.asked, self.names = asked, names
        super().__init__(f"schema {asked!r} matches {len(names)} schemas that differ only by case: "
                         f"{', '.join(repr(n) for n in names)}. Which one is meant?")


def exact_schema(rows: list[dict], asked: str) -> str:
    """n175: the schema's name as the metadata spells it. The metadata query compares case-insensitively, but the SQL
    analytics endpoint resolves names in queries case-sensitively ("Invalid object name 'Shop.addresses'" when the
    lakehouse schema is "shop"), so every query must use the name the metadata returns. Two names that differ only by
    case raise SchemaAmbiguous; rows without a schema name keep the name asked for."""
    names = sorted({str(r["table_schema"]) for r in rows
                    if r.get("table_schema") and str(r["table_schema"]).lower() == str(asked).lower()})
    if len(names) > 1:
        if asked in names:                      # an exact match is not a guess: "shop" means shop when Shop also exists
            return asked
        raise SchemaAmbiguous(asked, names)
    return names[0] if names else asked


@dataclass
class Column:
    name: str
    data_type: str = "string"
    nullable: bool | None = None       # None: the source did not say (only the Databricks reader reads is_nullable)


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)          # declared primary key, if any
    foreign_keys: list[tuple[list[str], str, list[str]]] = field(default_factory=list)  # (cols, target, target cols)
    schema: str = "dbo"
    tags: dict[str, dict[str, str]] = field(default_factory=dict)  # column -> {tag: value}, where the catalog has tags (Unity Catalog)

    @property
    def column_names(self) -> list[str]:
        return [c.name for c in self.columns if c.name.upper() not in TECH_COLS]

    def has(self, col: str) -> bool:
        return col.lower() in {c.lower() for c in self.column_names}

    def col(self, name: str) -> str:
        """Column name in the table's own casing."""
        for c in self.column_names:
            if c.lower() == name.lower():
                return c
        raise KeyError(name)


@dataclass
class Schema:
    tables: dict[str, Table] = field(default_factory=dict)
    schema: str = "dbo"
    asked: str | None = None           # n175: the name the caller typed, when it differs from the metadata's (schema)
    left_out: list[dict] | None = None  # HARDEN1: tables and columns whose names hold a control character (refused_names.py)

    def __iter__(self):
        return iter(self.tables.values())

    def __getitem__(self, name: str) -> Table:
        return self.tables[name]

    def __contains__(self, name: str) -> bool:
        return name in self.tables

    def __len__(self) -> int:
        return len(self.tables)

    @classmethod
    def from_information_schema(cls, columns, keys=None, schema: str = "dbo") -> "Schema":
        """columns: iterable of (table_schema, table_name, column_name, data_type, ordinal) or dicts
        with those keys (case-insensitive). keys: optional rows from KEYS_SQL."""
        rows = [_row(row, ["table_schema", "table_name", "column_name", "data_type", "ordinal_position"]) for row in columns]
        exact = exact_schema(rows, schema)
        s = cls(schema=exact, asked=schema if exact != schema else None)
        schema = exact
        for r in rows:
            if r["table_schema"] and str(r["table_schema"]) != schema:
                continue
            t = s.tables.setdefault(r["table_name"], Table(r["table_name"], schema=schema))
            t.columns.append(Column(r["column_name"], str(r["data_type"] or "string").lower()))
        fks: dict[tuple[str, str], tuple[list[str], str, list[str]]] = {}
        for row in keys or []:
            r = _row(row, ["table_name", "constraint_type", "column_name", "ordinal_position",
                           "constraint_name", "ref_table", "ref_column", "ref_schema"])
            t = s.tables.get(r["table_name"])
            if t is None:
                continue
            if r["constraint_type"] == "PRIMARY KEY":
                t.keys.append(r["column_name"])
            elif r["constraint_type"] == "FOREIGN KEY" and r["ref_table"] and (not r["ref_schema"] or str(r["ref_schema"]) == schema):
                # a foreign key into another schema has no target in this plan; it is left out rather than mis-linked
                fk = fks.setdefault((t.name, r["constraint_name"]), ([], r["ref_table"], []))
                fk[0].append(r["column_name"])
                fk[2].append(r["ref_column"])
        for (tname, _), fk in fks.items():
            s.tables[tname].foreign_keys.append(fk)
        return leave_out(s)

    @classmethod
    def from_sql(cls, execute, schema: str = "dbo", with_keys: bool = True) -> "Schema":
        """execute(sql) -> iterable of rows (tuples or dict-like)."""
        literal = schema.replace("'", "''")                      # the name goes into a quoted literal; keep it one
        columns = list(execute(COLUMNS_SQL.format(schema=literal)))
        keys = []
        if with_keys:
            try:
                keys = list(execute(KEYS_SQL.format(schema=literal)))
            except Exception:  # lakehouse endpoints have no constraints; that's fine
                keys = []
        return cls.from_information_schema(columns, keys, schema=schema)

    @classmethod
    def from_spark(cls, spark, lakehouse_schema: str = "dbo", database: str | None = None) -> "Schema":
        """Lakehouse tables via the Spark catalog. `database` is what Spark lists: a schema of the attached lakehouse, or
        `lakehouse.schema` for another one. Without it: the schema asked for, or Spark's current one when that is dbo (a
        lakehouse without schemas has its tables there). NBDOC1: before, a schema given alone was only a label and the
        current schema was read, so the plan came out empty, or with another schema's tables under this name."""
        s = cls(schema=lakehouse_schema)
        db = database or (spark.catalog.currentDatabase() if lakehouse_schema.lower() == "dbo" else lakehouse_schema)
        for t in spark.catalog.listTables(db):
            if t.tableType and t.tableType.upper() == "TEMPORARY":
                continue
            name = "`" + str(t.name).replace("`", "``") + "`"
            try:                                   # listColumns(name, dbName) is deprecated since Spark 3.4: one quoted name
                cols = spark.catalog.listColumns("`" + str(db).replace("`", "``") + "`." + name)
            except Exception:  # noqa: BLE001 — `db` has several parts, or an older Spark that does not parse the quoted name
                try:
                    cols = spark.catalog.listColumns(f"{db}.{name}")
                except Exception:  # noqa: BLE001
                    cols = spark.catalog.listColumns(t.name, db)
            s.tables[t.name] = Table(t.name, [Column(c.name, c.dataType) for c in cols], schema=lakehouse_schema)
        return leave_out(s)

    @classmethod
    def from_rayfin_metadata(cls, path, schema: str | None = None) -> "Schema":
        """The metadata.json that `npx rayfin connector add` writes: columns, SQL types and nullability per table
        (no keys, no foreign keys for a lakehouse — inference still runs). schema=None takes the first schema in the file."""
        import json
        d = json.loads(Path(path).read_text(encoding="utf-8")) if not isinstance(path, dict) else path
        schemas = d.get("schemas", [])
        chosen = next((x for x in schemas if schema is None or x.get("schemaName", "").lower() == schema.lower()), None)
        if chosen is None:
            raise ValueError(f"schema {schema!r} not in metadata.json (has {[x.get('schemaName') for x in schemas]})")
        s = cls(schema=chosen.get("schemaName", "dbo"))
        for t in chosen.get("tables", []):
            s.tables[t["tableName"]] = Table(t["tableName"], [Column(c["columnName"], str(c.get("dataType", "string")).lower())
                                                              for c in t.get("columns", [])], schema=s.schema)
        return leave_out(s)

    def to_rows(self) -> list[dict]:
        return [{"table_schema": self.schema, "table_name": t.name, "column_name": c.name, "data_type": c.data_type,
                 "ordinal_position": i + 1} for t in self for i, c in enumerate(t.columns)]


def _row(row, names: list[str]) -> dict:
    if hasattr(row, "keys"):
        lower = {k.lower(): row[k] for k in row.keys()}
        return {n: lower.get(n) for n in names}
    if hasattr(row, "asDict"):  # Spark Row
        return _row(row.asDict(), names)
    return dict(zip(names, list(row) + [None] * (len(names) - len(row))))
