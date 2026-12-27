"""Connect, the file route (docs/CONNECT-DESIGN.md 1.4): a load notebook for a customer who can only export files.

The customer puts CSV files (and Excel workbooks) under `Files/connect/<entity>/` of a lakehouse. `spec()` takes the
tables and column types from a `Schema` (the schema export of `connect_export.py`, a pack, or a plan's schema) and
`cells()` writes a PySpark notebook that, per entity:

- lists the files of the entity's folder with their modification time (Spark's `binaryFile` source, without the content);
- skips every file whose name is already recorded as loaded, so no file is loaded twice, and says so when such a file has
  changed since;
- reads a new file as text, checks its header against the expected columns, converts each column to its type, and refuses
  the whole file (nothing of it written) when a column is missing, a row has a different number of fields than the header,
  or a value cannot be read as its type (unless ON_BAD_VALUE is "null");
- appends the rows to `bronze.<entity>` and records the file in `bronze.krusgraph_connect_files`;
- reports freshness as the modification time of the newest file in the folder.

The notebook prints and keeps counts, names, types, statuses and times only: never a row or a value. It installs nothing
and calls nothing outside the lakehouse. It writes only tables it created itself (table property `krusgraph.connect`).

Verified, and how (B3, 15 November 2026): unit tests, and the notebook run on a local PySpark 4.0.1 session with parquet
tables (tests/test_b3_connect_files_spark.py; Delta is not available in a local Spark). Not run in Fabric. Two things
rest on Microsoft's documentation and were not tried: that a relative `Files/...` path resolves to the notebook's default
lakehouse, and that the same folder is mounted at `/lakehouse/default` for pandas (used for Excel only).
No tool, route or workload screen uses this module yet.

NR1 (30 November 2026), for a customer whose ERP gives only CSV or Excel exports: `python -m fabric_backend.connect_files
FOLDER` writes the notebook from the export files themselves (schema_from_files: the columns from each table's header,
the types from the values, a leading zero keeps a column text; the delimiter and the decimal comma as the files have
them). ENCODING "auto" (the new default) reads each file as UTF-8, with or without a byte order mark, and a file that is
not UTF-8 as windows-1252, which is read as ISO-8859-1 with its 32 extra characters put right, because Spark 4 refuses
the name windows-1252. A file read with the wrong delimiter is refused with the separator its header holds. Verified on
a local PySpark 4.0.1 with the synthetic exports in tests/fixtures/erp_csv_rehearsal (tests/test_b3_connect_files_spark.py);
not run in Fabric.
"""
from __future__ import annotations

import json
import re

from . import notebook
from .schema import Schema

STATE = "krusgraph_connect_files"
FOLDER = "Files/connect"

# A source column type (Spark's, or SQL Server's as the schema export gives it) -> the Spark type the notebook casts to.
# Anything else is kept as text and listed in the notebook's first cell.
_TYPES = {
    "int": "int", "integer": "int", "bigint": "bigint", "long": "bigint", "smallint": "smallint", "short": "smallint",
    "tinyint": "smallint",                                 # SQL Server's tinyint is 0 to 255, Spark's is -128 to 127
    "byte": "smallint", "bit": "boolean", "boolean": "boolean", "bool": "boolean",
    "decimal": "decimal(38,10)", "numeric": "decimal(38,10)", "money": "decimal(19,4)", "smallmoney": "decimal(10,4)",
    "double": "double", "float": "double",                 # SQL Server's float is 8 bytes by default
    "real": "float", "date": "date",
    "timestamp": "timestamp", "timestamp_ntz": "timestamp", "datetime": "timestamp", "datetime2": "timestamp",
    "smalldatetime": "timestamp", "datetimeoffset": "timestamp",
}
_TEXT = {"string", "varchar", "nvarchar", "char", "nchar", "text", "ntext", "uniqueidentifier", "xml", "sysname"}
_DECIMAL = re.compile(r"^(decimal|numeric)\s*\(\s*(\d{1,2})\s*(?:,\s*(\d{1,2})\s*)?\)$")
_SAFE_NAME = re.compile(r"^[^/\\*?\[\]{}`\x00-\x1f]+$")     # a folder name and a table name: no path, glob or quote characters
_ALLOWED_OVERRIDES = set(_TYPES.values()) | {"string"}
# The CSV settings the notebook's parameters cell starts with (each can be changed there before a run).
CSV_DEFAULTS = {"delimiter": ",", "encoding": "auto", "decimal_comma": False, "date_format": ""}
_ENCODINGS = ("auto", "utf-8", "windows-1252", "cp1252", "iso-8859-1")


def spark_type(data_type: str) -> tuple[str, bool]:
    """(the Spark type a column is cast to, whether the source type was recognised)."""
    t = " ".join(str(data_type or "string").lower().split())
    m = _DECIMAL.match(t)
    if m:
        precision, scale = int(m.group(2)), int(m.group(3) or 0)
        if 1 <= precision <= 38 and scale <= precision:
            return f"decimal({precision},{scale})", True
    base = t.split("(")[0].strip()
    if base in _TYPES:
        return _TYPES[base], True
    return "string", base in _TEXT


def _check_name(kind: str, name: str) -> str:
    if not name or name != name.strip() or name in (".", "..") or not _SAFE_NAME.match(name):
        raise ValueError(f"The {kind} name {name!r} cannot be a folder under Files/connect or a table name "
                         "(no slash, backslash, backtick, wildcard or leading or trailing space). Nothing was written.")
    return name


def spec(schema: Schema, tables: list[str] | None = None, bronze_schema: str = "bronze", folder: str = FOLDER,
         schemas_enabled: bool = True, types: dict[str, dict[str, str]] | None = None, owner: str | None = None,
         csv: dict | None = None) -> dict:
    """What the notebook loads: one entity per table of `schema` (or of `tables`), each with its columns and Spark types.

    `types` overrides a column's type per table ({"orders": {"row_version": "string"}}); `owner` is the mark written on
    every table the notebook creates (default: the source schema's name), so it never appends to someone else's table.
    `csv` sets the parameters cell's CSV settings (CSV_DEFAULTS: delimiter, encoding, decimal_comma, date_format)."""
    settings = {**CSV_DEFAULTS, **(csv or {})}
    if set(settings) != set(CSV_DEFAULTS):
        raise ValueError(f"csv takes {', '.join(CSV_DEFAULTS)}; it was given {', '.join(sorted(set(settings) - set(CSV_DEFAULTS)))}.")
    if not isinstance(settings["delimiter"], str) or len(settings["delimiter"]) != 1 or settings["delimiter"] in "\r\n\"":
        raise ValueError(f"The delimiter is one character such as ';' or ','; it was given {settings['delimiter']!r}.")
    if str(settings["encoding"]).lower() not in _ENCODINGS:
        raise ValueError(f"The encoding is one of {', '.join(_ENCODINGS)}; it was given {settings['encoding']!r}.")
    wanted = list(tables) if tables is not None else [t.name for t in schema]
    missing = [t for t in wanted if t not in schema]
    if missing:
        raise ValueError(f"Not in the schema {schema.schema!r}: {', '.join(missing)}. It holds: "
                         f"{', '.join(t.name for t in schema) or 'no tables'}.")
    if not wanted:
        raise ValueError("No tables to load: the schema is empty.")
    _check_name("bronze schema", bronze_schema)
    overrides = types or {}
    for table, cols in overrides.items():
        if table not in wanted:
            raise ValueError(f"types names the table {table!r}, which is not loaded.")
        for column, t in cols.items():
            if not schema[table].has(column):
                raise ValueError(f"types names the column {table}.{column}, which the table does not have.")
            if t not in _ALLOWED_OVERRIDES and not _DECIMAL.match(t):
                raise ValueError(f"types gives {table}.{column} the type {t!r}; use one of {', '.join(sorted(_ALLOWED_OVERRIDES))} "
                                 "or decimal(p,s).")
    entities = []
    for name in wanted:
        table = schema[name]
        _check_name("table", name)
        if name.lower() == STATE:
            raise ValueError(f"A table cannot be called {STATE}: the notebook keeps its own record there.")
        if not table.column_names:
            raise ValueError(f"The table {name} has no columns to load.")
        seen: set[str] = set()
        columns = []
        by_name = {c.name: c for c in table.columns}
        over = {k.lower(): v for k, v in overrides.get(name, {}).items()}
        for col in table.column_names:
            if col.lower() in seen:
                raise ValueError(f"The table {name} has the column {col} twice (names differ only in case).")
            seen.add(col.lower())
            cast, known = spark_type(over.get(col.lower()) or by_name[col].data_type)
            columns.append({"name": col, "type": cast, "source_type": by_name[col].data_type, "known": known})
        entities.append({"entity": name, "columns": columns})
    lowered = [e["entity"].lower() for e in entities]
    if len(set(lowered)) != len(lowered):
        raise ValueError("Two tables have the same name but for case; a folder and a table per entity need distinct names.")
    return {"folder": folder.rstrip("/"), "bronze_schema": bronze_schema, "schemas_enabled": bool(schemas_enabled),
            "owner": owner or f"connect-files/{schema.schema}", "source_schema": schema.schema, "entities": entities,
            "csv": settings}


def kept_as_text(s: dict) -> list[str]:
    """`table.column (source type)` for every column whose source type was not recognised and is loaded as text."""
    return [f"{e['entity']}.{c['name']} ({c['source_type']})" for e in s["entities"] for c in e["columns"] if not c["known"]]


def _table_name(s: dict, table: str) -> str:
    return f"{s['bronze_schema']}.{table}" if s["schemas_enabled"] else f"{s['bronze_schema']}_{table}"


PARAMETERS = '''CONNECT_FOLDER = {folder}   # one folder per entity under it, in this notebook's default lakehouse
BRONZE_SCHEMA = {bronze}       # where the tables go (on a lakehouse without schemas: a prefix)
TABLE_FORMAT = "delta"         # lakehouse tables are Delta; leave as it is
DELIMITER = {delimiter}# the field separator of the CSV files; many exports use ";"
ENCODING = {encoding}# "auto": UTF-8 (with or without a byte order mark), and windows-1252 for a file that is
                               # not valid UTF-8; or name one: "UTF-8", "windows-1252", "ISO-8859-1"
DECIMAL_COMMA = {decimal_comma}# True when numbers are written 1234,5 (spaces are removed; 1.234,5 is refused)
DATE_FORMAT = {date_format}# "" reads 2026-11-15; otherwise a Spark pattern such as "dd.MM.yyyy"
TIMESTAMP_FORMAT = ""          # "" reads 2026-11-15 08:30:00; otherwise a Spark pattern
ON_BAD_VALUE = "refuse"        # "refuse": a file with a value that is not of its column's type is not loaded at all;
                               # "null": the file is loaded with those values empty, and the count is reported
READ_EXCEL = True              # .xlsx files are read with pandas and openpyxl (first sheet); False leaves them unread
LOCAL_FILES_ROOT = "/lakehouse/default"   # where the default lakehouse is mounted for pandas (Excel only)'''

SETUP = '''import json
import os
from datetime import datetime, timezone
from urllib.parse import unquote, urlparse

from pyspark.sql import functions as F

# entity -> its columns and the type each is converted to. Written by Krusgraph from the schema; edit a type here if the
# files hold something else.
ENTITIES = {entities}
SCHEMAS_ENABLED = {schemas_enabled}
# Written on every table this notebook creates as the property krusgraph.connect: a table carrying another value (or none)
# belongs to someone else, and this notebook never writes to it.
OWNER = {owner}
STATE = {state}
RUN_AT = datetime.now(timezone.utc).replace(microsecond=0)
NUMERIC = ("int", "bigint", "smallint", "double", "float", "decimal")

if ON_BAD_VALUE not in ("refuse", "null"):
    raise ValueError('ON_BAD_VALUE is "refuse" or "null". Nothing was written.')
if len(DELIMITER) != 1:
    raise ValueError("DELIMITER is one character. Nothing was written.")

# windows-1252 (the Windows default for Swedish and other Western European text) is read as ISO-8859-1, which every Spark
# version accepts (Spark 4 refuses the name windows-1252), and its 32 characters at bytes 0x80-0x9F (the euro sign,
# typographic quotes, dashes) are then put right: the two encodings are the same everywhere else, å, ä and ö included.
WINDOWS_1252 = ("windows-1252", "cp1252", "cp-1252", "win-1252", "1252")
_C1 = "".join(chr(c) for c in range(0x80, 0xA0))
_CP1252 = "".join(chr(c) if c in (0x81, 0x8D, 0x8F, 0x90, 0x9D) else bytes([c]).decode("cp1252") for c in range(0x80, 0xA0))
_FIX_1252 = str.maketrans(_C1, _CP1252)


def q(*parts):
    """A table name with every part quoted, for names with spaces or other characters."""
    return ".".join("`" + str(p).replace("`", "``") + "`" for p in parts if p)


def target(table):
    return q(BRONZE_SCHEMA, table) if SCHEMAS_ENABLED else q(f"{{BRONZE_SCHEMA}}_{{table}}")


def col(name):
    return F.col("`" + name.replace("`", "``") + "`")


def is_ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("krusgraph.connect") == OWNER


# Guard before anything is read or written: no target is someone else's table.
for _t in list(ENTITIES) + [STATE]:
    if not is_ours_or_absent(target(_t)):
        raise ValueError(f"{{target(_t)}} exists and was not written by this notebook (for {{OWNER}}); nothing was written. "
                         "Choose another BRONZE_SCHEMA.")
if SCHEMAS_ENABLED:
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(BRONZE_SCHEMA)}}")


def append(df, table):
    name = target(table)
    if not is_ours_or_absent(name):
        raise ValueError(f"{{name}} exists and was not written by this notebook; it was left as it is.")
    new = not spark.catalog.tableExists(name)
    df.write.format(TABLE_FORMAT).mode("append").saveAsTable(name)
    if new:
        spark.sql(f"ALTER TABLE {{name}} SET TBLPROPERTIES ('krusgraph.connect' = '{{OWNER.replace(chr(39), chr(39) * 2)}}')")


STATE_COLUMNS = "entity string, file_name string, file_modified timestamp, file_bytes long, status string, rows long, at timestamp"


def record(entity, f, status, rows=None):
    """One line per event, appended: 'started' before a file's rows are written, 'loaded' after, 'refused' with no rows."""
    row = [(entity, f["name"], f["modified"], f["bytes"], status, rows, datetime.now(timezone.utc).replace(microsecond=0))]
    append(spark.createDataFrame(row, STATE_COLUMNS), STATE)


def recorded(entity):
    """file name -> its 'started' and 'loaded' lines, for the files of one entity."""
    out = {{}}
    if spark.catalog.tableExists(target(STATE)):
        lines = spark.read.table(target(STATE)).filter(F.col("entity") == entity)
        for r in lines.withColumn("modified_s", F.col("file_modified").cast("long")).collect():
            out.setdefault(r["file_name"], {{}})[r["status"]] = r
    return out


def list_files(entity):
    """The entity's files with name, modification time (UTC, whole seconds) and size. The content is not read here."""
    try:
        rows = (spark.read.format("binaryFile").load(f"{{CONNECT_FOLDER}}/{{entity}}")
                .select("path", F.col("modificationTime").cast("long").alias("modified_s"), "length").collect())
    except Exception as e:  # noqa: BLE001 - the folder does not exist yet: nothing to load, said in the summary
        if "PATH_NOT_FOUND" in str(e) or "Path does not exist" in str(e):
            return None
        raise
    files = [{{"path": r["path"], "name": unquote(os.path.basename(urlparse(r["path"]).path)), "modified_s": r["modified_s"],
              "modified": datetime.fromtimestamp(r["modified_s"], timezone.utc), "bytes": r["length"]}} for r in rows]
    return sorted(files, key=lambda f: (f["modified_s"], f["name"]))


def read_csv(f, encoding):
    windows = encoding.lower() in WINDOWS_1252
    df = (spark.read.option("header", "true").option("sep", DELIMITER).option("encoding", "ISO-8859-1" if windows else encoding)
          .option("quote", '"').option("escape", '"').option("multiLine", "true").option("mode", "FAILFAST")
          .option("inferSchema", "false").csv(f["path"]))
    if windows:
        df = df.select(*[F.translate(col(c), _C1, _CP1252).alias(c.translate(_FIX_1252)) for c in df.columns])
    return df


def read_text(f):
    """(the file's rows as text, the encoding they were read with). With ENCODING "auto" a file is read as UTF-8 first;
    when that gives a replacement character (a byte that is not UTF-8) in the header or any value, it is read again as
    windows-1252."""
    if ENCODING.lower() != "auto":
        return read_csv(f, ENCODING), ENCODING
    df = read_csv(f, "UTF-8")
    broken = F.lit(False)
    for c in df.columns:
        broken = broken | F.coalesce(F.instr(col(c), "\ufffd") > 0, F.lit(False))
    if any("\ufffd" in c for c in df.columns) or df.filter(broken).limit(1).count():
        return read_csv(f, "windows-1252"), "windows-1252"
    return df, "UTF-8"


def read_xlsx(entity, f):
    import pandas as pd
    local = os.path.join(LOCAL_FILES_ROOT, CONNECT_FOLDER, entity, f["name"])
    pdf = pd.read_excel(local, sheet_name=0, dtype=str, engine="openpyxl")
    names = [str(c) for c in pdf.columns]
    rows = [tuple(None if pd.isna(v) else str(v) for v in r) for r in pdf.itertuples(index=False, name=None)]
    return spark.createDataFrame(rows, ", ".join("`" + n.replace("`", "``") + "` string" for n in names))


def delimiter_hint(f):
    """When the file's first line holds another usual separator and not DELIMITER: the reason to give, else None.
    Only the first line is read, and only the separator is named."""
    first = spark.read.text(f["path"]).limit(1).collect()
    line = first[0][0] if first else ""
    other = [d for d in (";", ",", "\\t", "|") if d != DELIMITER and d in line]
    if not other or DELIMITER in line:
        return None
    return f"the header holds {{other[0]!r}} and not {{DELIMITER!r}}: the file looks separated by {{other[0]!r}}; set DELIMITER = {{other[0]!r}}"


def typed(name, kind, as_text):
    """One column converted to its type. A value that cannot be read becomes NULL here and is counted by the caller.
    try_cast and try_to_timestamp return NULL instead of stopping, with ANSI mode on or off."""
    if kind == "string":
        return col(name)
    text = "trim(`" + name.replace("`", "``") + "`)"
    if as_text and DECIMAL_COMMA and kind.startswith(NUMERIC):
        text = f"replace(translate({{text}}, ' {{chr(160)}}', ''), ',', '.')"      # 1 234,5 -> 1234.5; a space or a no-break space
    if as_text and kind == "date" and DATE_FORMAT:
        return F.try_to_timestamp(F.expr(text), F.lit(DATE_FORMAT)).cast("date")
    if as_text and kind == "timestamp" and TIMESTAMP_FORMAT:
        return F.try_to_timestamp(F.expr(text), F.lit(TIMESTAMP_FORMAT))
    return F.expr(f"try_cast({{text}} as {{kind}})")


summary = {{}}


def load(entity):
    """Load the entity's new files into its bronze table. Counts, names and times only are kept and printed."""
    columns = ENTITIES[entity]
    out = {{"files_found": 0, "loaded": [], "skipped": [], "refused": [], "rows_loaded": 0, "newest_file": None}}
    summary[entity] = out
    files = list_files(entity)
    if files is None:
        out["folder"] = f"{{CONNECT_FOLDER}}/{{entity}} does not exist yet"
        return out
    out["files_found"] = len(files)
    if files:
        out["newest_file"] = max(f["modified"] for f in files).strftime("%Y-%m-%dT%H:%M:%SZ")
    seen = recorded(entity)
    for f in files:
        lines = seen.get(f["name"], {{}})
        ext = os.path.splitext(f["name"])[1].lower()
        if "loaded" in lines:
            was = lines["loaded"]
            changed = was["modified_s"] != f["modified_s"] or was["file_bytes"] != f["bytes"]
            out["skipped"].append({{"file": f["name"], "why": "loaded before; the file has changed since and was not loaded again "
                                   "(give a corrected file a new name)" if changed else "loaded before"}})
            continue
        if "started" in lines:
            out["skipped"].append({{"file": f["name"], "why": "a run stopped while loading this file; a person must check "
                                   f"{{target(entity)}} before it is loaded again"}})
            continue
        if ext not in (".csv", ".xlsx") or (ext == ".xlsx" and not READ_EXCEL):
            out["skipped"].append({{"file": f["name"], "why": "not read: not a .csv or .xlsx file" if ext not in (".csv", ".xlsx")
                                   else "not read: READ_EXCEL is False"}})
            continue
        why, bad, rows, df, read_as = None, {{}}, None, None, None
        try:
            raw, read_as = read_text(f) if ext == ".csv" else (read_xlsx(entity, f), None)
            have = {{c.lstrip("\\ufeff").strip().lower(): c for c in raw.columns}}
            missing = [c for c, _ in columns if c.lower() not in have]
            if missing and ext == ".csv" and delimiter_hint(f):
                why = delimiter_hint(f)
            elif missing:
                why = "missing column(s): " + ", ".join(missing)
            else:
                extra = sorted(set(have) - {{c.lower() for c, _ in columns}})
                if extra:
                    out.setdefault("columns_ignored", {{}})[f["name"]] = extra
                raw = raw.select(*[col(have[c.lower()]).alias(c) for c, _ in columns])
                df = raw.select(*[typed(c, kind, ext == ".csv").alias(c) for c, kind in columns])
                checks = [F.count(F.lit(1)).alias("_rows")] + [
                    F.sum(F.when(col(c).isNotNull() & (F.trim(col(c)) != "") & typed(c, kind, ext == ".csv").isNull(), 1)
                          .otherwise(0)).alias(c) for c, kind in columns if kind != "string"]
                counted = raw.agg(*checks).collect()[0].asDict()
                rows = counted.pop("_rows")
                bad = {{c: int(n) for c, n in counted.items() if n}}
                if bad and ON_BAD_VALUE == "refuse":
                    why = "value(s) that are not of the column's type: " + ", ".join(f"{{c}} ({{n}})" for c, n in bad.items())
        except Exception as e:  # noqa: BLE001 - the file could not be read: refused with the kind of error, never its text
            malformed = "MALFORMED" in str(e) or "Malformed" in str(e)
            why = ((delimiter_hint(f) or "a row has a different number of fields than the header") if malformed
                   else f"could not be read ({{type(e).__name__}})")
        if why:
            record(entity, f, "refused")
            out["refused"].append({{"file": f["name"], "why": why, **({{"read_as": read_as}} if read_as == "windows-1252" else {{}})}})
            continue
        record(entity, f, "started")
        append(df, entity)
        record(entity, f, "loaded", rows)
        out["loaded"].append({{"file": f["name"], "rows": rows, **({{"values_left_empty": bad}} if bad else {{}}),
                              **({{"read_as": read_as}} if read_as == "windows-1252" else {{}})}})
        out["rows_loaded"] += rows
    return out
'''

FINISH = '''# ---- summary: counts, names and times only ----
for _e in ENTITIES:
    summary[_e]["bronze_rows"] = spark.read.table(target(_e)).count() if spark.catalog.tableExists(target(_e)) else 0
RESULT = {"run_at": RUN_AT.strftime("%Y-%m-%dT%H:%M:%SZ"), "folder": CONNECT_FOLDER, "entities": summary}
print(json.dumps(RESULT, indent=2, ensure_ascii=False))
'''


def cells(s: dict) -> list[tuple[str, str]]:
    """The notebook as (kind, text) cells: an introduction, the parameters, the setup, one cell per entity, the summary."""
    names = [e["entity"] for e in s["entities"]]
    text = kept_as_text(s)
    intro = (f"# Load file exports into {s['bronze_schema']}\n\n"
             f"Generated by Krusgraph for {len(names)} table(s) of `{s['source_schema']}`. Put each table's exported files in "
             f"its own folder under `{s['folder']}/` of this notebook's default lakehouse, for example "
             f"`{s['folder']}/{names[0]}/{names[0]}_2026-11-15.csv`, with the column names in the first row. CSV files and "
             "Excel workbooks (.xlsx, first sheet) are read.\n\n"
             f"Each run appends the files it has not loaded before to `{_table_name(s, '<table>')}` and records them in "
             f"`{_table_name(s, STATE)}`. A file is known by its name: it is never loaded twice, so give a corrected file a new "
             "name. A file with a missing column, a row with too few or too many fields, or a value that is not of its "
             "column's type is refused whole and nothing of it is written; the summary says why with counts, never with "
             "values. Freshness is the time of the newest file in each folder.\n\n"
             "The notebook reads only the files and writes only tables it created itself. It installs nothing and sends "
             "nothing anywhere.")
    if text:
        intro += ("\n\nLoaded as text, because the source type is not one this notebook converts: " + ", ".join(text) + ".")
    csv_ = {**CSV_DEFAULTS, **(s.get("csv") or {})}

    def value(name: str, v) -> str:                         # the value, padded so the comments stay in one column
        return (repr(v) if isinstance(v, bool) else json.dumps(v, ensure_ascii=False)).ljust(28 - len(name))
    params = PARAMETERS.format(folder=repr(s["folder"]), bronze=repr(s["bronze_schema"]),
                               delimiter=value("DELIMITER", csv_["delimiter"]), encoding=value("ENCODING", csv_["encoding"]),
                               decimal_comma=value("DECIMAL_COMMA", bool(csv_["decimal_comma"])),
                               date_format=value("DATE_FORMAT", csv_["date_format"]))
    entities = "{\n" + "".join(f"    {e['entity']!r}: {[(c['name'], c['type']) for c in e['columns']]!r},\n" for e in s["entities"]) + "}"
    setup = SETUP.format(entities=entities, schemas_enabled="True" if s["schemas_enabled"] else "False", owner=repr(s["owner"]),
                         state=repr(STATE))
    out = [("markdown", intro), ("parameters", params), ("code", setup.strip("\n"))]
    out += [("code", f"load({name!r})") for name in names]
    out.append(("code", FINISH.strip("\n")))
    return out


def source(s: dict, workspace_id: str = "", lakehouse_id: str = "", lakehouse_name: str = "") -> str:
    """The notebook as Fabric's notebook-content.py, with the lakehouse as its default when one is given."""
    return notebook.fabric_source(cells(s), notebook.notebook_metadata(workspace_id, lakehouse_id, lakehouse_name))


# ---------------------------------------------------------------- the notebook from the export files themselves -------
# NR1 (30 November 2026): for a customer with no schema export, the column names and types come from the files that will
# be uploaded. The same folder layout as in the lakehouse: one folder per table, its files in it.

_GUESSED = {"int": "bigint", "real": "double", "date": "date", "text": "string"}
_SPACED_NUMBER = re.compile(r"^[+-]?\d{1,3}(?:[ \u00a0]\d{3})+(?:,\d+)?$")       # 1 234,50: a thousands space, as Swedish exports write it


def decode(data: bytes) -> tuple[str, str]:
    """(the text, the encoding): UTF-8 with or without a byte order mark, and windows-1252 when the bytes are not UTF-8,
    the same choice the notebook's ENCODING = "auto" makes."""
    try:
        return data.decode("utf-8-sig"), "UTF-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "windows-1252"


def read_export(path) -> dict:
    """One export file as {header, rows, delimiter, encoding}: a .csv decoded as above, its delimiter the more frequent of
    ';' and ',' in the first line; an .xlsx its first sheet (platforms/local.read_xlsx, no library needed)."""
    import csv as _csv
    from pathlib import Path

    from .platforms import local
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        sheets = local.read_xlsx(path)
        header, rows = (sheets[0][1], sheets[0][2]) if sheets else ([], [])
        return {"header": header, "rows": rows, "delimiter": None, "encoding": None}
    text, encoding = decode(path.read_bytes())
    first = text.split("\n", 1)[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    rows = [r for r in _csv.reader(text.splitlines(), delimiter=delimiter) if any(c.strip() for c in r)]
    header = [h.strip() for h in rows[0]] if rows else []
    return {"header": header, "rows": rows[1:], "delimiter": delimiter, "encoding": encoding}


def _guess(values: list) -> tuple[str, bool]:
    """(the Spark type, whether a number was written with a decimal comma) from a column's values (platforms/local's
    rules: a value with a leading zero, 004711, keeps the column text)."""
    from .platforms import local
    plain = [re.sub(r"[ \u00a0]", "", v) if isinstance(v, str) and _SPACED_NUMBER.match(v) else v
             for v in values if v not in (None, "")]
    kind = local._guess_type(plain)
    comma = kind == "real" and any(isinstance(v, str) and "," in v for v in plain)
    return _GUESSED[kind], comma


def schema_from_files(root, schema_name: str = "bronze") -> tuple[Schema, dict, list[str]]:
    """(a Schema with one table per folder under `root`, the CSV settings for the notebook, notes) from the export files:
    each table's columns from its first file's header and their types from the values of all its files. Notes say what a
    person should look at: files that disagree on the delimiter or encoding, a header that differs between files."""
    from pathlib import Path

    from .refused_names import leave_out, summary_line
    from .schema import Column, Table
    root = Path(root)
    out = Schema(schema=schema_name)
    delimiters, encodings, notes, comma = set(), {}, [], False
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".csv", ".xlsx"))
        if not files:
            notes.append(f"{folder.name}: no .csv or .xlsx file, left out")
            continue
        read = [(p, read_export(p)) for p in files]
        header = read[0][1]["header"]
        values: dict[str, list] = {h: [] for h in header}
        for p, r in read:
            if [h.lower() for h in r["header"]] != [h.lower() for h in header]:
                notes.append(f"{folder.name}/{p.name}: the header differs from {read[0][0].name}'s; the notebook matches columns "
                             "by name and refuses a file that lacks one")
            if r["delimiter"]:
                delimiters.add(r["delimiter"])
                encodings[f"{folder.name}/{p.name}"] = r["encoding"]
            index = {h.lower(): i for i, h in enumerate(r["header"])}
            for h in header:
                i = index.get(h.lower())
                values[h] += [row[i] if i is not None and i < len(row) else "" for row in r["rows"]]
        cols = []
        for h in header:
            t, c = _guess(values[h])
            comma = comma or c
            cols.append(Column(h, t))
        out.tables[folder.name] = Table(folder.name, cols, schema=schema_name)
    out = leave_out(out)
    if out.left_out:
        notes.append(summary_line(out.left_out))
    if not out.tables:
        raise ValueError(f"No table folder with a .csv or .xlsx file under {root}.")
    if len(delimiters) > 1:
        notes.append("the CSV files use different delimiters (" + " and ".join(sorted(delimiters)) + "); the notebook reads one: "
                     "load them in two runs or export them alike")
    settings = {**CSV_DEFAULTS, "delimiter": sorted(delimiters)[0] if len(delimiters) == 1 else ",", "decimal_comma": comma}
    if len(set(encodings.values())) > 1:
        notes.append("encodings differ between files (" + ", ".join(f"{k}: {v}" for k, v in sorted(encodings.items())) +
                     "); ENCODING \"auto\" reads each file as it is")
    return out, settings, notes


def main(argv: list[str] | None = None) -> int:
    """python -m fabric_backend.connect_files FOLDER [--out load_connect_files.ipynb]: the load notebook for the export
    files under FOLDER (one folder per table), with the types and CSV settings read from the files. Writes one file;
    sends nothing anywhere."""
    import argparse
    from pathlib import Path

    from .sap_demo36 import ipynb
    a = argparse.ArgumentParser(prog="python -m fabric_backend.connect_files", description=main.__doc__)
    a.add_argument("folder")
    a.add_argument("--out", default="load_connect_files.ipynb", help=".ipynb (to import into Fabric) or .py (Fabric's Git format)")
    a.add_argument("--bronze-schema", default="bronze")
    a.add_argument("--no-schemas", action="store_true", help="the lakehouse was created without schemas")
    args = a.parse_args(argv)
    schema, settings, notes = schema_from_files(args.folder, args.bronze_schema)
    s = spec(schema, bronze_schema=args.bronze_schema, schemas_enabled=not args.no_schemas, csv=settings,
             owner=f"connect-files/{args.bronze_schema}")
    out = Path(args.out)
    text = source(s) if out.suffix == ".py" else json.dumps(ipynb(cells(s)), indent=1, ensure_ascii=False) + "\n"
    out.write_text(text, encoding="utf-8")
    print(f"{out}: {len(s['entities'])} table(s), delimiter {settings['delimiter']!r}, decimal comma {settings['decimal_comma']}")
    for e in s["entities"]:
        print(f"  {e['entity']}: " + ", ".join(f"{c['name']} {c['type']}" for c in e["columns"]))
    for n in notes:
        print("  note: " + n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
