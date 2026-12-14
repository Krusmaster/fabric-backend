"""The synthetic SAP demo as an open mirroring landing zone (round TB2, 11 December 2026).

`fabric-backend sap-demo mirror` writes the 17 tables of `sap_demo.tables()` (every value made up) in the format of
Microsoft Fabric's open mirroring landing zone, to a local folder, and only with `--upload` sends that folder to a
mirrored database's landing zone in OneLake with the signed-in user's own token. It lets a maintainer prove the path
"SAP tables in an open mirrored database, read by Krusgraph" on synthetic data, without an SAP system and without any
extraction tool. Nothing here has run against Fabric: the format is written from the Learn pages below and tested on
local files and a fake HTTP sender only (tests/test_tb2_sap_landing.py).

What Microsoft Learn says, read on 11 December 2026 (each page's ms.date, and the page's updated_at where newer):

- "Open mirroring landing zone requirements and formats", learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format
  (ms.date 2025-09-09, updated 2026-02-03): one folder per table under `Files/LandingZone` of the mirrored database
  (`https://onelake.dfs.fabric.microsoft.com/<workspace id>/<mirrored database id>/Files/LandingZone/TableA`), optionally
  inside a schema folder named `<schemaname>.schema`; "Every table folder must contain a `_metadata.json` file" whose
  `keyColumns` are "the unique key columns"; "If `keyColumns` or `_metadata.json` isn't specified, then update/deletes
  aren't possible", and "once added `keyColumns` can't be changed". Data "in Parquet or delimited text format,
  including CSV"; a delimited text file "must have header row in the first row", and its `_metadata.json` carries
  `SchemaDefinition` (column names and the data types `String`, `Double`, `Int32` ...), `FileExtension` and
  `FileFormatTypeProperties` (`FirstRowAsHeader` true, `ColumnSeparator`, `QuoteCharacter`, `EscapeCharacter`,
  `NullValue`, `Encoding`); parquet files carry their own types. File names: "20 digits, like
  `00000000000000000001.parquet` for the first file", "in continuous numbers"; the service deletes processed files
  itself but leaves the last one. `__rowMarker__` is optional and "not recommended" in the initial load (the file is
  then an insert); in change files it "needs to be the final column": 0 insert, 1 update, 2 delete, 4 upsert; an
  updated row "must contain the full row data", a deleted row needs only the key columns. Rows apply in file order.
- "Tutorial: Configure open mirroring", learn.microsoft.com/fabric/mirroring/open-mirroring-tutorial (ms.date 2025-06-04):
  create the mirrored database in the portal; the landing zone URL is on its Home page.
- "How do I connect to OneLake?", learn.microsoft.com/fabric/onelake/onelake-access-api (cited in csn_onelake.py):
  OneLake speaks the ADLS Gen2 DFS API with a token for the Azure Storage audience. A file is written with three calls,
  "Path - Create" (`PUT ?resource=file`), "Path - Update" `action=append` and `action=flush`.

What the loader does and never does:

- It writes one initial file per table (no `__rowMarker__`) and, unless `--no-changes`, one change file for KNA1 and
  one for VBAK (CHANGES: an update, an upsert, an insert and the delete of that insert). Applied in order the change
  files leave every key, relationship and amount of `sap_demo.EXPECTED` as it was (final_tables() shows the end state),
  so the counts of docs/LIVE-TEST-SAP.md part 0 hold after replication too.
- `--tilde-names` writes the columns as `TABLE~FIELD` (`VBAK~VBELN`), a naming style some SAP extractions use. Since
  round TB3 Krusgraph reads the table's own TABLE~FIELD as FIELD (prefixed_names.py, docs/LIVE-TEST-SAP.md part 0c);
  the loader writes it so that this can be tried in Fabric.
- Upload: only with `upload=True` (`--upload`); without it the same plan is printed as a dry run. Every file is created
  with `If-None-Match: *`, so a file that is already there is never overwritten: the upload stops at the first one. It
  sends PUT and PATCH only, never DELETE, and never prints the token.

    tables_for(...)                 -> {table: (columns, types, rows)} with the prefix and naming applied
    landing_files(...)              -> [(relative path, bytes)] in the order they must arrive
    write(folder, ...)              -> the files written under folder
    final_tables(...)               -> the tables after the change files are applied as Learn describes
    check_landing_zone(url)         -> the URL, normalised, or ValueError
    upload(files, url, ...)         -> what was sent (or, as a dry run, would be)
"""
from __future__ import annotations

import io
import json
import os
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import sap_demo, sap_pack

ROW_MARKER = "__rowMarker__"
INSERT, UPDATE, DELETE, UPSERT = 0, 1, 2, 4
FIRST, SECOND = "00000000000000000001", "00000000000000000002"
HOST_SUFFIX = "onelake.dfs.fabric.microsoft.com"
STORAGE_RESOURCE = "https://storage.azure.com"
TOKEN_ENV = "ONELAKE_TOKEN"
NULL = "NULL"                                   # the CSV files' NullValue: an empty SAP field stays an empty string
FORMATS = ("csv", "parquet")
LEARN = {
    "format": "https://learn.microsoft.com/fabric/mirroring/open-mirroring-landing-zone-format",
    "tutorial": "https://learn.microsoft.com/fabric/mirroring/open-mirroring-tutorial",
    "onelake": "https://learn.microsoft.com/fabric/onelake/onelake-access-api",
}

# The change files: (marker, the row's values by column). Update and upsert rows are full rows; a delete row holds the
# key only. Applied in order they change two non-key columns and nothing else (CHANGED says which).
CHANGES: dict[str, list[tuple[int, dict]]] = {
    "KNA1": [
        (UPDATE, {"MANDT": "100", "KUNNR": "0000000011", "NAME1": "Demo Customer 11", "STRAS": "Demo Street 2", "PSTLZ": "11112",
                  "ORT01": "Demo City", "LAND1": "DE", "TELF1": "+00 000 0111", "ADRNR": "0000000202"}),
        (INSERT, {"MANDT": "100", "KUNNR": "0000000013", "NAME1": "Demo Customer 13", "STRAS": "Demo Street 4", "PSTLZ": "11114",
                  "ORT01": "Demo City", "LAND1": "DE", "TELF1": "", "ADRNR": ""}),
        (DELETE, {"MANDT": "100", "KUNNR": "0000000013"}),
    ],
    "VBAK": [
        (UPSERT, {"MANDT": "100", "VBELN": "0000000002", "AUART": "TA", "VBTYP": "C", "KUNNR": "0000000011", "VKORG": "1000",
                  "NETWR": 100.00, "WAERK": "EUR", "ERDAT": "20261003", "AEDAT": "20261005", "KNUMV": "0000000502"}),
        (INSERT, {"MANDT": "100", "VBELN": "0000000003", "AUART": "TA", "VBTYP": "C", "KUNNR": "0000000012", "VKORG": "1000",
                  "NETWR": 10.00, "WAERK": "EUR", "ERDAT": "20261006", "AEDAT": "20261006", "KNUMV": "0000000503"}),
        (DELETE, {"MANDT": "100", "VBELN": "0000000003"}),
    ],
}
CHANGED = {("KNA1", "0000000011", "TELF1"): "+00 000 0111", ("VBAK", "0000000002", "AEDAT"): "20261005"}


def key_columns(table: str) -> list[str]:
    """The SAP pack's key of a demo table (MANDT first; CLIENT for ADRC and ADR6): the landing zone's keyColumns.
    SAPX1: without the SAP pack (private_ext.py) there is no key to write, and the landing says so."""
    t = sap_pack.load("sap")["tables"].get(table)
    if t is None:
        from . import private_ext
        if not private_ext.sap_installed():
            raise private_ext.NotInstalled("the SAP landing demo's key columns")
        raise KeyError(table)
    return list(t["key"])


def column_name(table: str, column: str, tilde: bool = False) -> str:
    """VBELN, or VBAK~VBELN with tilde=True."""
    return f"{table}~{column}" if tilde else column


def tables_for(prefix: str = "", tilde: bool = False, full: bool = False) -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """The demo tables under the names they land with: the folder name is prefix + the SAP name (`VBAK`, or `sap_vbak`
    with the prefix `sap_`, lower case as the lakehouse demo writes it)."""
    out = {}
    for name, (cols, kinds, rows) in sap_demo.tables(full=full).items():
        out[_folder(name, prefix)] = ([column_name(name, c, tilde) for c in cols], list(kinds), list(rows))
    return out


def _folder(name: str, prefix: str) -> str:
    return prefix + name.lower() if prefix else name


def metadata(table: str, cols: list[str], kinds: list[str], fmt: str, tilde: bool = False, changes: bool = False) -> dict:
    """The table folder's `_metadata.json`. Parquet: keyColumns only (types are in the files). CSV: also the schema
    and the file properties Learn lists for delimited text; with change files the schema names __rowMarker__ too."""
    meta: dict = {"keyColumns": [column_name(table, c, tilde) for c in key_columns(table)]}
    if fmt == "csv":
        columns = [{"Name": c, "DataType": "String" if k == "string" else "Double", "IsNullable": True} for c, k in zip(cols, kinds)]
        if changes:
            columns.append({"Name": ROW_MARKER, "DataType": "Int32", "IsNullable": True})
        meta.update({
            "SchemaDefinition": {"Columns": columns},
            "FileFormat": "CSV",
            "FileExtension": "csv",
            "FileFormatTypeProperties": {"FirstRowAsHeader": True, "RowSeparator": "\r\n", "ColumnSeparator": ",",
                                         "QuoteCharacter": "\"", "EscapeCharacter": "\"", "NullValue": NULL,
                                         "Encoding": "UTF-8"},
        })
    return meta


def _csv(cols: list[str], kinds: list[str], rows: list[tuple]) -> bytes:
    """Every text value quoted (an empty SAP field is "" and stays a string), numbers bare, a missing value NULL."""
    def cell(v, k):
        if v is None:
            return NULL
        if k == "string":
            return '"' + str(v).replace('"', '""') + '"'
        return format(Decimal(str(v)).quantize(Decimal("0.01")) if k != "int32" else Decimal(int(v)), "f")
    lines = [",".join('"' + c.replace('"', '""') + '"' for c in cols)]
    lines += [",".join(cell(v, k) for v, k in zip(r, kinds)) for r in rows]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def _parquet(cols: list[str], kinds: list[str], rows: list[tuple]) -> bytes:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as e:                                           # not a dependency of Krusgraph: installed by hand
        raise RuntimeError("--format parquet needs pyarrow: pip install pyarrow (or use the default --format csv)") from e
    types = [pa.string() if k == "string" else (pa.int32() if k == "int32" else pa.decimal128(15, 2)) for k in kinds]
    arrays = []
    for i, t in enumerate(types):
        values = [r[i] for r in rows]
        if pa.types.is_decimal(t):
            values = [None if v is None else Decimal(str(v)).quantize(Decimal("0.01")) for v in values]
        arrays.append(pa.array(values, type=t))
    buf = io.BytesIO()
    pq.write_table(pa.Table.from_arrays(arrays, names=cols), buf)
    return buf.getvalue()


def _data(cols, kinds, rows, fmt: str) -> bytes:
    return _csv(cols, kinds, rows) if fmt == "csv" else _parquet(cols, kinds, rows)


def change_rows(table: str, cols: list[str], tilde: bool = False) -> list[tuple]:
    """The change file's rows of a table in its column order, __rowMarker__ last; a delete row holds only the key."""
    plain = [c.split("~", 1)[1] if tilde else c for c in cols]
    return [tuple(values.get(c) for c in plain) + (marker,) for marker, values in CHANGES[table]]


def landing_files(prefix: str = "", tilde: bool = False, fmt: str = "csv", changes: bool = True, full: bool = False,
                  schema_folder: str | None = None) -> list[tuple[str, bytes]]:
    """(path under Files/LandingZone, content) in the order they must arrive: per table its _metadata.json, then
    00000000000000000001 (the initial rows, no __rowMarker__), then 00000000000000000002 (the change file) where
    CHANGES has one. schema_folder puts the tables in `<schema>.schema/` (Learn: a schema landing zone)."""
    if fmt not in FORMATS:
        raise ValueError(f"format must be one of {', '.join(FORMATS)}")
    if schema_folder is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema_folder):
        raise ValueError("schema folder: letters, digits and _ only")
    base = f"{schema_folder}.schema/" if schema_folder else ""
    out: list[tuple[str, bytes]] = []
    for name, (cols, kinds, rows) in sap_demo.tables(full=full).items():
        folder = base + _folder(name, prefix)
        named = [column_name(name, c, tilde) for c in cols]
        has_changes = changes and name in CHANGES
        meta = metadata(name, named, kinds, fmt, tilde, has_changes)
        out.append((f"{folder}/_metadata.json", (json.dumps(meta, indent=2) + "\n").encode("utf-8")))
        out.append((f"{folder}/{FIRST}.{fmt}", _data(named, kinds, rows, fmt)))
        if has_changes:
            out.append((f"{folder}/{SECOND}.{fmt}", _data(named + [ROW_MARKER], kinds + ["int32"], change_rows(name, named, tilde), fmt)))
    return out


def write(folder: str | Path, **kwargs) -> list[Path]:
    """landing_files(**kwargs) written under folder, which mirrors Files/LandingZone. Existing files are not
    overwritten: a folder that already holds one of them is refused (write to a new folder)."""
    folder = Path(folder)
    files = landing_files(**kwargs)
    clash = [p for p, _ in files if (folder / p).exists()]
    if clash:
        raise FileExistsError(f"{folder} already holds {clash[0]} (and {len(clash) - 1} more): write to a new folder")
    written = []
    for rel, data in files:
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(path)
    return written


def final_tables(changes: bool = True, full: bool = False) -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """The demo tables as the mirrored database should hold them once every file is applied, following Learn's table
    of __rowMarker__: insert adds, update and upsert replace the row with the same key (or add it), delete removes
    it. With the plain SAP names (no prefix, no TABLE~FIELD)."""
    out = {}
    for name, (cols, kinds, rows) in sap_demo.tables(full=full).items():
        key = [cols.index(c) for c in key_columns(name)]
        current = [tuple(r) for r in rows]
        for marker, values in (CHANGES.get(name, []) if changes else []):
            row = tuple(values.get(c) for c in cols)
            k = tuple(row[i] for i in key)
            same = [i for i, r in enumerate(current) if tuple(r[j] for j in key) == k]
            if marker == INSERT:
                current.append(row)
            elif marker in (UPDATE, UPSERT):
                if same:
                    current[same[0]] = row
                else:
                    current.append(row)
            elif marker == DELETE:
                current = [r for i, r in enumerate(current) if i not in same]
        out[name] = (cols, kinds, current)
    return out


def check_landing_zone(url: str) -> str:
    """The landing zone URL as the mirrored database's Home page shows it: https://<...>onelake.dfs.fabric.microsoft.com/
    <workspace>/<mirrored database>/Files/LandingZone. Anything else is refused (ValueError), so an upload cannot be
    pointed at another item's Tables or at another host."""
    u = urlsplit((url or "").strip())
    host = (u.hostname or "").lower()
    parts = [p for p in u.path.split("/") if p]
    if u.scheme != "https" or not (host == HOST_SUFFIX or host.endswith("-" + HOST_SUFFIX)):
        raise ValueError(f"the landing zone must be on https://{HOST_SUFFIX}/ (the URL on the mirrored database's Home page)")
    if u.query or u.fragment or len(parts) != 4 or parts[2:] != ["Files", "LandingZone"]:
        raise ValueError("the landing zone URL ends in /<workspace>/<mirrored database>/Files/LandingZone")
    return f"https://{host}/{'/'.join(parts)}"


def token_from_az() -> str:
    """A token for the Azure Storage audience (OneLake), from $ONELAKE_TOKEN or the Azure CLI. Never printed."""
    if os.environ.get(TOKEN_ENV):
        return os.environ[TOKEN_ENV]
    cmd = ["az", "account", "get-access-token", "--resource", STORAGE_RESOURCE, "--query", "accessToken", "-o", "tsv"]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise RuntimeError(f"no OneLake token: run `az login`, or set {TOKEN_ENV} to a token for {STORAGE_RESOURCE}") from None


def _urllib_send(method: str, url: str, headers: dict, body: bytes) -> int:
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def requests_for(files: list[tuple[str, bytes]], landing_zone: str) -> list[tuple[str, str, int]]:
    """(method, url, bytes) of every call an upload sends, in order: per file Path - Create (PUT ?resource=file, never
    over an existing file), append and flush. Never a DELETE."""
    base = check_landing_zone(landing_zone)
    out = []
    for rel, data in files:
        url = f"{base}/{quote(rel, safe='/~')}"
        out += [("PUT", f"{url}?resource=file", 0)]
        if data:
            out += [("PATCH", f"{url}?action=append&position=0", len(data))]
        out += [("PATCH", f"{url}?action=flush&position={len(data)}", 0)]
    return out


def upload(files: list[tuple[str, bytes]], landing_zone: str, upload: bool = False, token_provider=None, send=None) -> dict:
    """Send files to the landing zone, or (upload=False, the default) say what would be sent. Stops at the first call
    that does not succeed; a file that is already there (409 or 412 on create) is never overwritten."""
    calls = requests_for(files, landing_zone)
    plan = [f"{m} {u} ({n} bytes)" if n else f"{m} {u}" for m, u, n in calls]
    if not upload:
        return {"dry_run": True, "files": len(files), "calls": plan, "sent": 0,
                "next": "nothing was sent; run again with --upload to send these files"}
    token = (token_provider or token_from_az)()
    send = send or _urllib_send
    data = dict(files)
    base = check_landing_zone(landing_zone)
    sent = 0
    for method, url, _ in calls:
        rel = url[len(base) + 1:].split("?", 1)[0]
        body = data[_unquote(rel)] if "action=append" in url else b""
        headers = {"Authorization": f"Bearer {token}", "x-ms-version": "2023-11-03", "Content-Length": str(len(body))}
        if "resource=file" in url:
            headers["If-None-Match"] = "*"                            # never over an existing file
        status = send(method, url, headers, body)
        if status not in (200, 201, 202):
            why = "already there, not overwritten" if status in (409, 412) else f"HTTP {status}"
            return {"dry_run": False, "files": len(files), "calls": plan, "sent": sent, "stopped_at": f"{method} {url}", "why": why}
        sent += 1
    return {"dry_run": False, "files": len(files), "calls": plan, "sent": sent}


def _unquote(path: str) -> str:
    from urllib.parse import unquote
    return unquote(path)
