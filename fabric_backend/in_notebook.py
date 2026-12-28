"""NBDOC1: the few pieces a person's own Fabric notebook needs around the library (docs/USE-IN-A-NOTEBOOK.md).

    spark_sql(spark)            run the counting queries of evidence.validate on the notebook's Spark session
    tsql(connection)            the same, and plan_from(execute=...), over `notebookutils.data.connect_to_artifact(...)`
    write_files(files, folder)  write a draft's {path: text} under a folder, such as one in the lakehouse's Files
    small_wheel(folder)         the installed package as a wheel without the website's films, for a Fabric environment

Nothing here calls Fabric's REST API, and only `write_files` and `small_wheel` write: files, in the folder given."""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import zipfile
from pathlib import Path, PurePosixPath

from .dialects import DATABRICKS, TSQL

LEFT_OUT = "fabric_backend/static/media/"      # the website's films and pictures: most of the package's size, no code


def spark_sql(spark):
    """execute(sql) -> rows as dicts, in Spark SQL. The dialect is the one the engine has for Spark (backticks, COUNT)."""
    def execute(sql: str) -> list[dict]:
        return [r.asDict() for r in spark.sql(sql).collect()]
    execute.dialect = DATABRICKS
    return execute


def tsql(connection):
    """execute(sql) -> rows as dicts, over a connection whose query(sql) returns a pandas DataFrame, as the one of
    `notebookutils.data.connect_to_artifact` does. An empty value comes back as None (pandas makes it NaN)."""
    def execute(sql: str) -> list[dict]:
        df = connection.query(sql)
        return df.astype(object).where(df.notna(), None).to_dict("records")
    execute.dialect = TSQL
    return execute


def write_files(files: dict[str, str], folder) -> list[Path]:
    """Write {relative path: text} under `folder` and return the paths. A file with the same name is replaced; a path that
    would land outside the folder is refused before anything is written."""
    root = Path(folder)
    for rel in files:
        p = PurePosixPath(rel)
        if p.is_absolute() or ".." in p.parts or "\\" in rel:
            raise ValueError(f"{rel!r} is not a path inside the folder")
    out = []
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        out.append(p)
    return out


def small_wheel(folder) -> Path:
    """Write the installed fabric-backend package to `folder` as a wheel without LEFT_OUT, and return its path. The code,
    the packs and the licence files are the installed ones, unchanged; only the website's films are missing, so do not run
    the server from it. Needs a normal install (`pip install`), not an editable one."""
    from importlib.metadata import distribution
    dist = distribution("fabric-backend")
    info = f"fabric_backend-{dist.version}.dist-info"
    skip = {f"{info}/{n}" for n in ("RECORD", "INSTALLER", "REQUESTED", "direct_url.json")}
    names = sorted(n for n in (f.as_posix() for f in dist.files or [])
                   if n.startswith(("fabric_backend/", info + "/")) and not n.startswith(LEFT_OUT)
                   and "__pycache__" not in n and n not in skip)
    if "fabric_backend/__init__.py" not in names or f"{info}/WHEEL" not in names:
        raise RuntimeError("fabric-backend is not installed from a wheel here (an editable install?); install it with pip first")
    path = Path(folder) / f"fabric_backend-{dist.version}-py3-none-any.whl"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = io.StringIO()
    rows = csv.writer(record, lineterminator="\n")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            data = Path(dist.locate_file(n)).read_bytes()
            z.writestr(n, data)
            rows.writerow([n, "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode(), len(data)])
        rows.writerow([f"{info}/RECORD", "", ""])
        z.writestr(f"{info}/RECORD", record.getvalue())
    return path
