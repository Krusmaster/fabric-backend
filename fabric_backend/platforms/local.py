"""The local adapter: what the local stdio server (mcp_server.py) and the 20-minute demo (demo_app.py) read, behind the
same boundary as Fabric (platforms/base.py).

1. Read: INFORMATION_SCHEMA over an ODBC connection string (a Fabric SQL analytics endpoint, warehouse or SQL database,
   or a SQL Server reached with Windows or SQL sign-in); a SQLite database built from the synthetic shop seed or from a
   folder of CSV and Excel files (one table per file or sheet); or a columns list (an INFORMATION_SCHEMA.COLUMNS
   export), which gives a plan from names and no rows.
2. Run SQL: pyodbc with the string as given (T-SQL), or SQLite reading the engine's T-SQL through
   dialects.sqlite_sql. Nothing is written except by create_views over ODBC, and only when asked.
3. Build: the stdio server drafts what the Fabric adapter builds (TMDL, ontology, views, the silver notebook) from
   the same plan; FABRIC_SOURCE_KIND says which kind of source the string reaches, and with SQLServer the drafts that
   only make sense for a Fabric item answer `unsupported` with the reason (OdbcPlatform.unsupported).

Moved here from demo_app.py and mcp_server.py in round n13 without a change to any answer (tests/test_golden.py);
both modules still export the old names.
"""
from __future__ import annotations

import csv
import datetime as _dt
import re
import sqlite3
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

from ..dialects import TSQL, sqlite_sql
from ..schema import Schema
from .base import Platform, Unsupported, connection

_SAFE_NAME = re.compile(r"[^A-Za-z0-9_]+")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2})?)?$")
_INT_RE = re.compile(r"^[+-]?\d{1,18}$")
_LEADING_ZERO = re.compile(r"^[+-]?0\d")              # n150: 0000000010 (SAP's VBELN), 000010: a code, kept as text
_FLOAT_RE = re.compile(r"^[+-]?(\d+[.,]\d*|\d*[.,]\d+|\d+)([eE][+-]?\d+)?$")
_LONG_DIGITS = re.compile(r"^[+-]?\d{19,}$")          # review M4: past an INTEGER's 18 safe digits, an id stays text


# ------------------------------------------------------------------ the demo's sources -----------------------------

@dataclass
class Source:
    """What the demo is connected to. `execute` is None for a columns list (plan only, no counts)."""
    kind: str                                        # sample | folder | odbc | columns
    label: str
    schema: Schema
    execute: object = None
    dialect: str = "sqlite"                          # sqlite | tsql
    notes: list[str] = field(default_factory=list)
    close: object = None
    unsupported: list[str] = field(default_factory=list)   # files or parts the demo cannot read yet, with what would work
    empty: list[str] = field(default_factory=list)         # tables loaded without a row

    @property
    def has_data(self) -> bool:
        return self.execute is not None


def _patindex(pattern, text):
    """T-SQL's PATINDEX for the two patterns the engine writes, '%[^0]%' and (COPREAD1, lost_zeros.py) '%[^0123456789]%': the
    1-based place of the first character that is not a zero, or not a digit, 0 when there is none (SQLite has no PATINDEX)."""
    if pattern == "%[^0123456789]%":
        return None if text is None else next((i for i, c in enumerate(str(text), 1) if c not in "0123456789"), 0)
    if pattern != "%[^0]%":
        raise ValueError("PATINDEX: only '%[^0]%' is supported here")
    if text is None:
        return None
    s = str(text)
    n = len(s) - len(s.lstrip("0"))
    return 0 if n == len(s) else n + 1


def _sqlite_execute(con: sqlite3.Connection):
    """The engine writes T-SQL; SQLite needs COUNT instead of COUNT_BIG and LIMIT instead of TOP (dialects.sqlite_sql)."""
    con.create_function("PATINDEX", 2, _patindex, deterministic=True)    # F2: propose.recount strips leading zeros with it
    con.create_function("LEN", 1, lambda x: None if x is None else len(str(x).rstrip(" ")), deterministic=True)   # COPREAD1: as T-SQL's
    con.create_function("CONCAT", -1, lambda *xs: "".join("" if x is None else str(x) for x in xs), deterministic=True)

    def execute(sql: str):
        cur = con.execute(sqlite_sql(sql))
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    return execute


def sample_source() -> Source:
    """The synthetic shop schema and rows from fabric_backend.seed in an in-memory SQLite database."""
    from ..seed import SCHEMAS, rows, schema
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute("ATTACH DATABASE ':memory:' AS shop")
    for name, ddl in SCHEMAS.items():
        con.execute(f"CREATE TABLE shop.[{name}] ({ddl})")
        data = [tuple(v.isoformat() if isinstance(v, (_dt.date, _dt.datetime)) else v for v in r) for r in rows()[name]]
        con.executemany(f"INSERT INTO shop.[{name}] VALUES ({','.join('?' * len(data[0]))})", data)
    return Source("sample", "Synthetic shop data (seven tables, no real company)", schema("shop"), _sqlite_execute(con), "sqlite",
                  ["Synthetic rows from fabric_backend.seed: invented shop names, no customer data."], con.close)


_IDENT_BAD = re.compile(r"[\[\]\x00-\x1f\"'`]")


def _column_name(header: str, i: int) -> str:
    """A column name SQLite and the engine's bracket quoting both accept: brackets, quotes and control characters
    become underscores (SQLite does not take the T-SQL `]]` escape inside [...])."""
    name = _IDENT_BAD.sub("_", str(header)).strip() or f"column_{i + 1}"
    return name


def _table_name(stem: str, used: set[str]) -> str:
    name = _SAFE_NAME.sub("_", stem.strip()).strip("_") or "table"
    if name[0].isdigit():
        name = "t_" + name
    base, i = name, 2
    while name.lower() in used:                                     # SQLite compares table names without case
        name, i = f"{base}_{i}", i + 1
    used.add(name.lower())
    return name


def _guess_type(values: list) -> str:
    """int, real, date or text from the non-empty values; a column with mixed content is text, and so is one where a
    value starts with a zero before another digit (a code such as 0000000010, which a number would turn into 10)."""
    vals = [v for v in values if v not in (None, "")]
    if not vals:
        return "text"
    if all(isinstance(v, bool) for v in vals):
        return "int"
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        return "int" if all(float(v).is_integer() and abs(v) < 2 ** 63 for v in vals) else "real"
    s = [str(v).strip() for v in vals]
    if any(_LEADING_ZERO.match(x) or _LONG_DIGITS.match(x) for x in s):
        return "text"
    if all(_INT_RE.match(x) for x in s):
        return "int"
    if all(_FLOAT_RE.match(x) for x in s):
        return "real"
    if all(_DATE_RE.match(x) for x in s):
        return "date"
    return "text"


def _coerce(v, t: str):
    if v in (None, ""):
        return None
    if t == "int":
        # review M4: int(float("9007199254740993")) is 9007199254740992; a digit string and an int are read exactly,
        # only a float (an Excel number, 12.0) goes through float
        try:
            if isinstance(v, (bool, int)):
                return int(v)
            if isinstance(v, str) and _INT_RE.match(v.strip()):
                return int(v.strip())
            return int(float(v))
        except (TypeError, ValueError, OverflowError):
            return None
    if t == "real":
        try:
            return float(str(v).replace(",", ".")) if isinstance(v, str) else float(v)
        except (TypeError, ValueError):
            return None
    return str(v)


def read_csv(path: Path) -> tuple[list[str], list[list]]:
    """Header and rows; the delimiter is sniffed (comma or semicolon, as Excel exports it in Swedish and German locales)."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    sample = text[:4096]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return [], []
    header = [h.strip() or f"column_{i + 1}" for i, h in enumerate(rows[0])]
    return header, [r[:len(header)] + [""] * (len(header) - len(r)) for r in rows[1:]]


_XLSX_DATE_FORMATS = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "p": "http://schemas.openxmlformats.org/package/2006/relationships"}


def read_xlsx(path: Path) -> list[tuple[str, list[str], list[list]]]:
    """Every sheet of an .xlsx workbook as (sheet name, header, rows), with no library beyond the standard one:
    shared and inline strings, numbers, booleans, and date cells (by their number format) as ISO dates.
    Formulas give their cached value. Merged cells, rich text colours and charts are ignored."""
    out = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
        date_styles: set[int] = set()
        if "xl/styles.xml" in names:
            st = ET.fromstring(z.read("xl/styles.xml"))
            custom = {int(nf.get("numFmtId")): nf.get("formatCode", "") for nf in st.iter(f"{{{_NS['m']}}}numFmt") if nf.get("numFmtId", "").isdigit()}
            xfs = st.find("m:cellXfs", _NS)
            for i, xf in enumerate(xfs.findall("m:xf", _NS) if xfs is not None else []):
                fid = int(xf.get("numFmtId", "0"))
                code = custom.get(fid, "").lower()
                if fid in _XLSX_DATE_FORMATS or (code and re.search(r"[ymd]", re.sub(r"\[[^]]*]|\"[^\"]*\"", "", code)) and "0" not in code):
                    date_styles.add(i)
        rels = {}
        if "xl/_rels/workbook.xml.rels" in names:
            for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).findall("p:Relationship", _NS):
                rels[rel.get("Id")] = rel.get("Target")
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        for sheet in wb.find("m:sheets", _NS).findall("m:sheet", _NS):
            target = rels.get(sheet.get(f"{{{_NS['r']}}}id"), "")
            target = target.lstrip("/")
            part = target if target.startswith("xl/") else "xl/" + target             # relative or absolute targets both occur
            if part not in names:
                continue
            grid: dict[int, dict[int, object]] = {}
            row_no = 0
            for row_el in ET.fromstring(z.read(part)).iter(f"{{{_NS['m']}}}row"):
                row_no = int(row_el.get("r")) if str(row_el.get("r", "")).isdigit() else row_no + 1
                col_no = 0
                for c in row_el.findall("m:c", _NS):
                    ref = c.get("r")                                       # optional: without it the cell follows the previous one
                    m_ref = re.match(r"([A-Z]+)(\d+)$", ref or "")
                    if m_ref:
                        col_no = 0
                        for ch in m_ref.group(1):
                            col_no = col_no * 26 + ord(ch) - 64
                        row = int(m_ref.group(2))
                    else:
                        col_no += 1
                        row = row_no
                    col = col_no
                    t, v = c.get("t"), c.find("m:v", _NS)
                    if t == "s" and v is not None:
                        val = shared[int(v.text)] if int(v.text) < len(shared) else ""
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{{{_NS['m']}}}t"))
                    elif t == "b" and v is not None:
                        val = v.text == "1"
                    elif v is None or v.text is None:
                        val = ""
                    elif t in ("str", "e", "d"):                          # formula string, error, ISO date cell
                        val = v.text
                    else:
                        num = float(v.text)
                        if int(c.get("s", "0")) in date_styles and 0 < num < 2958466:
                            d = _dt.datetime(1899, 12, 30) + _dt.timedelta(days=num)
                            val = d.date().isoformat() if num == int(num) else d.replace(microsecond=0).isoformat(sep=" ")
                        else:
                            val = int(num) if num.is_integer() and abs(num) < 2 ** 63 else num
                    grid.setdefault(row, {})[col] = val
            if not grid:
                continue
            width = max(max(r) for r in grid.values())
            ordered = [[grid.get(r, {}).get(c, "") for c in range(1, width + 1)] for r in sorted(grid)]
            ordered = [r for r in ordered if any(x not in ("", None) for x in r)]
            if not ordered:
                continue
            header = [str(h).strip() or f"column_{i + 1}" for i, h in enumerate(ordered[0])]
            out.append((sheet.get("name", "Sheet"), header, ordered[1:]))
    return out


def folder_source(folder: str | Path, schema_name: str = "data") -> Source:
    """Every .csv and .xlsx in the folder becomes a table in a local SQLite database (in memory, gone when the demo
    stops): the file name is the table name, a workbook with several sheets gives one table per sheet."""
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"{folder} is not a folder")
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".csv", ".xlsx") and not p.name.startswith("~$"))
    other = sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() not in (".csv", ".xlsx")
                   and not p.name.startswith(("~$", ".")))
    if not files:
        raise FileNotFoundError(f"no .csv or .xlsx files in {folder}" + (f" (found {', '.join(other[:5])}: {_ADVICE}" if other else ""))
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute(f"ATTACH DATABASE ':memory:' AS [{schema_name}]")
    used: set[str] = set()
    rows_out, notes, loaded, empty = [], [], 0, []
    unsupported = [f"{n}: {_UNSUPPORTED.get(Path(n).suffix.lower(), _ADVICE)}" for n in other]
    for p in files:
        try:
            sheets = read_xlsx(p) if p.suffix.lower() == ".xlsx" else [("", *read_csv(p))]
        except Exception as e:                                     # noqa: BLE001 - one bad file never stops the demo
            notes.append(f"{p.name}: could not be read ({type(e).__name__}: {e})")
            continue
        for sheet, header, data in sheets:
            if not header:
                notes.append(f"{p.name}{' / ' + sheet if sheet else ''}: empty, skipped")
                continue
            name = _table_name(p.stem if len(sheets) == 1 else f"{p.stem}_{sheet}", used)
            seen: set[str] = set()
            cols = []
            for i, h in enumerate(header):
                h = _column_name(h, i)
                base, k = h, 2
                while base.lower() in seen:
                    base, k = f"{h}_{k}", k + 1
                seen.add(base.lower()); cols.append(base)
            types = [_guess_type([r[i] for r in data]) for i in range(len(cols))]
            try:
                con.execute(f"CREATE TABLE [{schema_name}].[{name}] (" + ", ".join(f"[{c}] {t.upper()}" for c, t in zip(cols, types)) + ")")
                con.executemany(f"INSERT INTO [{schema_name}].[{name}] VALUES ({','.join('?' * len(cols))})",
                                [tuple(_coerce(v, t) for v, t in zip(r, types)) for r in data])
            except Exception as e:                                 # noqa: BLE001 - one table that SQLite refuses never stops the demo
                con.execute(f"DROP TABLE IF EXISTS [{schema_name}].[{name}]")
                notes.append(f"{p.name}{' / ' + sheet if sheet else ''}: could not be loaded ({type(e).__name__}: {e})")
                continue
            for i, (c, t) in enumerate(zip(cols, types)):
                rows_out.append({"table_schema": schema_name, "table_name": name, "column_name": c, "data_type": t, "ordinal_position": i + 1})
            loaded += 1
            if not data:
                empty.append(name)
            notes.append(f"{p.name}{' / ' + sheet if sheet else ''} → {name}: {len(data)} rows, {len(cols)} columns")
    if not loaded:
        con.close()
        raise ValueError("no file in the folder could be read: " + "; ".join(notes))
    unsupported += [n.split(" (")[0] + ": could not be read; save it again as .xlsx or as CSV (UTF-8)" for n in notes if "could not be" in n]
    return Source("folder", f"{loaded} table(s) from {folder}", Schema.from_information_schema(rows_out, schema=schema_name),
                  _sqlite_execute(con), "sqlite", notes, con.close, unsupported, empty)


_ADVICE = "save it as .xlsx or as CSV (UTF-8) to load it"
_UNSUPPORTED = {".xls": "the old Excel format; open it in Excel and save as .xlsx", ".xlsb": "binary Excel; save as .xlsx",
                ".accdb": "an Access database; export the tables to Excel or CSV", ".mdb": "an Access database; export the tables to Excel or CSV",
                ".json": "JSON is not read yet; export the table as CSV", ".xml": "XML is not read yet; export the table as CSV",
                ".parquet": "Parquet is not read here; export the table as CSV, or paste its columns as a list",
                ".pbix": "a Power BI file is not read here; export its tables as CSV, or paste their columns as a list",
                ".pdf": "a PDF report has no table to read; ask for the export behind it", ".bak": "a database backup; restore it to a SQL Server and connect over ODBC",
                ".sql": "a script is not run here; restore the database and connect over ODBC, or list its columns"}
_TABLE_HEADERS = ("table_name", "tablename", "table", "tabell", "tabellnamn", "tabellnamnet", "object", "entity", "objekt", "register")
_COLUMN_HEADERS = ("column_name", "columnname", "column", "kolumn", "kolumnnamn", "field", "fieldname", "field_name", "falt", "fält", "faltnamn", "fältnamn", "attribute")
_TYPE_HEADERS = ("data_type", "datatype", "type", "typ", "datatyp", "field_type", "fieldtype")
_SCHEMA_HEADERS = ("table_schema", "schema", "schemanamn")


def _norm_header(h: str) -> str:
    return re.sub(r"[\s.]+", "_", str(h).strip().lower().strip('"'))


# FIRST3 (27 December 2026): the names a Fabric user has at hand are `schema.table.column`, `[schema].[table].[column]`
# and a CREATE TABLE script. Read as `table.column` they gave one table named after the schema, without a word about it.
_PART = r'(?:\[(?:[^\]]|\]\])+\]|"[^"]+"|`[^`]+`|[^\s.,;:()\[\]"`]+)'
_PATH_LINE = re.compile(rf"^({_PART}(?:\s*\.\s*{_PART}){{1,3}})(?:\s+(.+))?$")
_CREATE_TABLE = re.compile(rf"\bCREATE\s+(?:\w+\s+){{0,2}}?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?({_PART}(?:\s*\.\s*{_PART}){{0,3}})\s*\(", re.I)
_NOT_A_COLUMN = {"constraint", "primary", "foreign", "unique", "check", "index", "period", "key", "exclude", "like"}


def _bare(part: str) -> str:
    """A name without its brackets, quotes or backticks."""
    p = part.strip()
    return p[1:-1].replace("]]", "]") if len(p) > 2 and p[0] + p[-1] in ("[]", '""', "``") else p


def _parts(path: str) -> list[str]:
    return [_bare(x) for x in re.findall(_PART, path)]


def _with_schema(found: list[tuple[str, str, str, str]]) -> list[tuple[str, str, str]]:
    """(schema, table, column, type) to (table, column, type). A table name that two schemas share keeps its schema in
    front, so two tables never become one."""
    schemas: dict[str, set[str]] = {}
    for sch, t, _c, _y in found:
        schemas.setdefault(t.casefold(), set()).add(sch.casefold())
    return [(f"{sch}_{t}" if sch and len(schemas[t.casefold()]) > 1 else t, c, y) for sch, t, c, y in found]


def _top_level(body: str) -> list[str]:
    """The comma-separated parts of a CREATE TABLE's parenthesis, commas inside `decimal(10, 2)` or a name left alone."""
    out, depth, quote, cur = [], 0, "", ""
    for ch in body:
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "['\"`":
            quote = "]" if ch == "[" else ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                break
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    return out + [cur]


def _create_table_columns(text: str) -> list[tuple[str, str, str]]:
    """The tables, columns and types of the CREATE TABLE statements in a script. Nothing is run; keys and constraints
    written in the script are not read (the plan works from the names, as for every columns list)."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"--[^\n]*", " ", text)
    found = []
    for m in _CREATE_TABLE.finditer(text):
        path = _parts(m.group(1))
        for item in _top_level(text[m.end():]):
            c = re.match(rf"\s*({_PART})\s*(.*)$", item, re.S)
            if not c or c.group(1).lower() in _NOT_A_COLUMN:
                continue
            typ = re.match(r"\[?([A-Za-z_][\w ]*?)\]?\s*(?:\(|\s|$)", c.group(2))
            word = typ.group(1) if typ else ""
            found.append((path[-2] if len(path) > 1 else "", path[-1], _bare(c.group(1)), "" if word.lower() == "as" else word))
    return _with_schema(found)


def _path_columns(lines: list[str]) -> list[tuple[str, str, str]]:
    """Lines that are all `schema.table.column` (or `database.schema.table.column`), or that quote their names; [] when
    the list is anything else, so `table.column` is read as before."""
    found = []
    for ln in lines:
        m = _PATH_LINE.match(ln.strip().rstrip(",;"))
        if not m or ln[:1].isspace():
            return []
        parts = _parts(m.group(1))
        found.append((parts, m.group(2) or ""))
    quoted = any(ch in ln for ln in lines for ch in '["`')
    if not found or (min(len(p) for p, _ in found) < 3 and not quoted):
        return []
    return _with_schema([(p[-3] if len(p) > 2 else "", p[-2], p[-1], y.strip()) for p, y in found])


def is_columns_list(text: str) -> bool:
    """Whether a file's text is a list of columns, not a table of data: a CREATE TABLE script, or a header row that names
    both a table and a column (an INFORMATION_SCHEMA.COLUMNS export)."""
    if _CREATE_TABLE.search(text):
        return True
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    head = {_norm_header(h) for h in next(csv.reader([first], delimiter=max(("\t", ";", ","), key=first.count)), [])}
    return bool(head & {"table_name", "tablename", "tabellnamn"} and head & {"column_name", "columnname", "kolumnnamn"})


def parse_columns(text: str) -> list[tuple[str, str, str]]:
    """(table, column, data type) from a columns list in any of the shapes a first meeting brings:
    - a table with headers (INFORMATION_SCHEMA.COLUMNS, or Table/Column/Type, Tabell/Kolumn/Typ), comma, semicolon or tab;
    - lines `table.column` or `table.column type`, and `schema.table.column`, with or without brackets or quotes;
    - CREATE TABLE statements;
    - lines `table: column, column, column`;
    - a table name on a line of its own followed by its columns, one per line, indented or after a `-`.
    A missing type is left empty (the plan then works from names alone)."""
    if _CREATE_TABLE.search(text):
        return _create_table_columns(text)
    lines = [ln.rstrip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    lines = [ln for ln in lines if ln.strip() and not ln.strip().startswith("#")]
    if not lines:
        return []
    paths = _path_columns(lines)
    if paths:
        return paths
    first = lines[0]
    delim = max(("\t", ";", ","), key=first.count)
    if first.count(delim):
        head = [_norm_header(h) for h in next(csv.reader([first], delimiter=delim))]
        ti = next((i for i, h in enumerate(head) if h in _TABLE_HEADERS), None)
        ci = next((i for i, h in enumerate(head) if h in _COLUMN_HEADERS), None)
        if ti is not None and ci is not None:
            yi = next((i for i, h in enumerate(head) if h in _TYPE_HEADERS), None)
            si = next((i for i, h in enumerate(head) if h in _SCHEMA_HEADERS), None)
            out = []
            for r in csv.reader(lines[1:], delimiter=delim):
                if len(r) > max(ti, ci) and r[ti].strip() and r[ci].strip():
                    out.append((r[si].strip() if si is not None and si < len(r) else "", r[ti].strip(), r[ci].strip(),
                                r[yi].strip() if yi is not None and yi < len(r) else ""))
            return _with_schema(out)
    out, current = [], None
    for ln in lines:
        stripped = ln.strip()
        if ":" in stripped and not stripped.endswith(":"):
            t, cols = stripped.split(":", 1)
            out += [(t.strip(), c.strip(), "") for c in re.split(r"[,;\t]", cols) if c.strip()]
            current = None
            continue
        parts = [x for x in re.split(r"[\t;,]|\s{2,}", stripped) if x.strip()]
        if len(parts) >= 2 and not ln[:1].isspace() and not stripped.startswith(("-", "*")):
            out.append((parts[0].strip(), parts[1].strip(), parts[2].strip() if len(parts) > 2 else ""))
            continue
        m = re.match(r"^([^\s.]+)\.([^\s]+)(?:\s+(.+))?$", stripped)
        if m and not ln[:1].isspace():
            out.append((m.group(1), m.group(2), (m.group(3) or "").strip()))
            current = None
            continue
        if ln[:1].isspace() or stripped.startswith(("-", "*")):
            if current:
                bits = stripped.lstrip("-* ").split(None, 1)
                if bits:
                    out.append((current, bits[0].strip(","), bits[1].strip() if len(bits) > 1 else ""))
            continue
        current = stripped.rstrip(":")
    return out


def _columns_rows(found: list[tuple[str, str, str]], schema_name: str) -> list[dict]:
    rows, pos = [], {}
    for t, c, typ in found:
        pos[t] = pos.get(t, 0) + 1
        rows.append({"table_schema": schema_name, "table_name": t, "column_name": c,
                     "data_type": (typ.split("(")[0].strip().lower() or "unknown"), "ordinal_position": pos[t]})
    return rows


def columns_source(path: str | Path, schema_name: str = "dbo") -> Source:
    """A columns list in a file: an INFORMATION_SCHEMA.COLUMNS export, or any shape parse_columns reads (.csv, .txt,
    or the first sheet of an .xlsx). The plan and the map, no counts and no questions."""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        sheets = read_xlsx(path)
        if not sheets:
            raise ValueError(f"{path.name}: no sheet with rows")
        _, header, data = sheets[0]
        text = "\n".join("\t".join(str(x) for x in r) for r in [header] + data)
    else:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    with_schema = list(csv.DictReader(text.splitlines()))
    if with_schema and "table_schema" in {k.strip().lower() for k in with_schema[0] if k}:
        s = Schema.from_information_schema([{k.strip().lower(): v for k, v in r.items() if k} for r in with_schema], schema=schema_name)
        if len(s):
            return Source("columns", f"columns list {path.name} (schema {schema_name})", s, None, "tsql",
                          ["A columns list has no rows: the plan is from names alone; the health check and the questions need a connection."])
    return pasted_source(text, schema_name, f"columns list {path.name}")


def pasted_source(text: str, schema_name: str = "dbo", label: str = "pasted columns list") -> Source:
    """A columns list pasted as text (from an e-mail, a document or a screenshot typed off): the plan from names only."""
    found = parse_columns(text)
    if not found:
        raise ValueError("no columns found in the list: each column needs its table. Write one line per column as "
                         "`table.column`, `table<tab>column` or `table: col1, col2`, or paste a table with the headers "
                         "table and column, or a CREATE TABLE script")
    s = Schema.from_information_schema(_columns_rows(found, schema_name), schema=schema_name)
    return Source("columns", f"{label} ({len(s)} table{'' if len(s) == 1 else 's'})", s, None, "tsql",
                  ["A columns list has no rows: the plan is from names alone; the health check and the questions need a connection."])


def odbc_source(dsn: str, schema_name: str = "dbo") -> Source:
    """A SQL Server, Azure SQL or Fabric SQL endpoint over ODBC. The connection string is never shown on the page."""
    try:
        import pyodbc
    except ImportError as e:
        raise RuntimeError("pyodbc is not installed: pip install pyodbc, and Microsoft ODBC Driver 18 for SQL Server") from e
    conn = pyodbc.connect(dsn)

    def execute(sql: str):
        cur = conn.cursor()
        cur.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    s = Schema.from_sql(execute, schema_name)
    if not len(s):
        conn.close()
        raise ValueError(f"schema {schema_name!r} has no tables for this sign-in")
    m = re.search(r"(?:server|addr|address)\s*=\s*([^;]+)", dsn, re.I)
    host = m.group(1).strip() if m else "the server"
    return Source("odbc", f"{host}, schema {schema_name}", s, execute, "tsql",
                  ["Read with your own sign-in over ODBC; the demo runs counting queries only, nothing is written."], conn.close)


def open_source(kind: str, value: str = "", schema_name: str = "") -> Source:
    kind = (kind or "sample").lower()
    if kind == "sample":
        return sample_source()
    if kind == "folder":
        return folder_source(value, schema_name or "data")
    if kind == "columns":
        return columns_source(value, schema_name or "dbo")
    if kind == "paste":
        return pasted_source(value, schema_name or "dbo")
    if kind == "odbc":
        return odbc_source(value, schema_name or "dbo")
    raise ValueError(f"unknown source kind {kind!r}: sample, folder, odbc, columns or paste")


# ------------------------------------------------------------------ an ODBC connection string ----------------------

_ODBC_SYNONYMS = {"server": ("server", "addr", "address", "network address"), "database": ("database", "initial catalog")}


def odbc_parts(dsn: str) -> dict[str, str]:
    """key -> value of an ODBC connection string: `;` inside `{...}` does not split, one layer of braces or quotes
    around a value is removed, keys are compared without case."""
    out: dict[str, str] = {}
    for m in re.finditer(r"\s*([^=;]+?)\s*=\s*(\{[^}]*\}|\"[^\"]*\"|'[^']*'|[^;]*)\s*(?:;|$)", dsn):
        k, v = m.group(1).lower(), m.group(2).strip()
        if len(v) >= 2 and v[0] + v[-1] in ("{}", '""', "''"):
            v = v[1:-1]
        out[k] = v
    return out


def odbc_part(dsn: str, key: str) -> str:
    parts = odbc_parts(dsn)
    for name in _ODBC_SYNONYMS.get(key.lower(), (key.lower(),)):
        if parts.get(name):
            return parts[name]
    return ""


def odbc_connection(dsn: str):
    """The stdio server's connection: pyodbc with the string as given, rows as dicts, DDL committed."""
    import pyodbc
    conn = pyodbc.connect(dsn)

    def execute(sql: str):
        cur = conn.cursor()
        cur.execute(sql)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def statement(sql: str) -> None:                       # DDL for create_views: no rows, committed
        cur = conn.cursor()
        cur.execute(sql)
        conn.commit()
    return connection(execute, dialect=TSQL, statement=statement, close=conn.close)


KINDS = {"lakehouse": "Lakehouse", "warehouse": "Warehouse", "sqldatabase": "SQLDatabase", "sqlserver": "SQLServer"}
FABRIC_ONLY = {"semantic_model_draft": "a Power BI semantic model in Direct Lake mode reads Delta tables through a Fabric SQL analytics endpoint",
               "ontology_draft": "a Fabric IQ ontology binds to tables of a Fabric item"}


def source_kind(raw: str | None) -> str:
    """FABRIC_SOURCE_KIND as one of KINDS' values (anything else is kept as given; empty is Lakehouse)."""
    raw = (raw if raw is not None else "Lakehouse").strip()
    return KINDS.get(raw.lower(), raw or "Lakehouse")


class OdbcPlatform(Platform):
    """A Fabric SQL endpoint, warehouse or SQL database, or a SQL Server, behind an ODBC connection string."""
    name = "odbc"
    title = "ODBC connection string (Fabric SQL endpoint or SQL Server)"
    dialect = TSQL

    def __init__(self, kind: str = "Lakehouse"):
        self.kind = kind

    def connect(self, dsn: str):
        return odbc_connection(dsn)

    def unsupported(self, tool: str) -> Unsupported | None:
        if tool in FABRIC_ONLY and self.kind == "SQLServer":
            return Unsupported(
                f"{tool} is Fabric-specific: {FABRIC_ONLY[tool]}; FABRIC_SOURCE_KIND is SQLServer, so there is no such endpoint or item.",
                ("For SQL Server, open the tables in Power BI Desktop (Import or DirectQuery) and use the plan's keys and relationships "
                 "from plan_backend, join_path or data_dictionary; dbt_schema, create_views and the rest work on SQL Server. "
                 "Mirror the database into Fabric (Mirrored database for SQL Server) to get the Fabric drafts." if tool == "semantic_model_draft"
                 else "Mirror the database into Fabric (Mirrored database for SQL Server) or use the plan directly; plan_backend, "
                      "join_path, data_dictionary, dbt_schema and create_views work on SQL Server."))
        if tool == "silver_notebook_draft" and self.kind != "Lakehouse":
            return Unsupported(
                f"The silver notebook writes Delta tables with Spark in a lakehouse; FABRIC_SOURCE_KIND is {self.kind}.",
                "Plan a lakehouse (FABRIC_SOURCE_KIND=Lakehouse), or mirror the tables into Fabric and add them to a lakehouse "
                "as OneLake shortcuts; answer_query_draft, create_views and the rest work on this source.")
        return None


class SqlitePlatform(Platform):
    """The demo's SQLite database: the synthetic shop, or a folder of CSV and Excel files loaded into memory."""
    name = "sqlite"
    title = "SQLite (synthetic shop data, or a folder of CSV / Excel files)"
    dialect = TSQL                                          # the engine's T-SQL, read through dialects.sqlite_sql

    def connect(self, con: sqlite3.Connection):
        return connection(_sqlite_execute(con), dialect=TSQL, close=con.close)


class ColumnsListPlatform(Platform):
    """An INFORMATION_SCHEMA.COLUMNS export: a plan from names, nothing to run SQL on."""
    name = "columns"
    title = "columns list (CSV export of INFORMATION_SCHEMA.COLUMNS)"

    def connect(self, *args, **kwargs):
        return None

    def read_schema(self, execute, schema: str) -> Schema:
        raise RuntimeError("a columns list has no connection: use columns_source(path, schema)")
