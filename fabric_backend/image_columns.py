"""Round BIN2, 23 December 2026: with the operator switch KRUSGRAPH_BIN2=1, a picture held in a binary column becomes a
text column a Power BI report can show. Off by default; with it off nothing here is called and every answer is as before.

BIN1 (direct_lake_columns.py) leaves every binary column out of a Direct Lake semantic model, because Direct Lake does
not allow one. With the switch on:

- the gold notebook (gold.spec, materialized lake views in Spark SQL) adds, for each binary column a view carries, a
  text column `<column>_image` holding a data URI, `data:image/<format>;base64,<base64>`. The format is read from the
  first bytes (JPEG FF D8 FF, PNG 89 50 4E 47, GIF 47 49 46 38, BMP 42 4D). A value that is no such
  picture, or whose data URI would be longer than LIMIT characters, is NULL in the image column, never an error. Built
  from Spark SQL's own functions (substring, hex, base64, octet_length, concat): no UDF, which a materialized lake view
  does not allow (create-materialized-lake-view.md).
- the semantic model takes such a column as a string column with `dataCategory: ImageUrl`, so a table, a matrix, a
  slicer or a multi-row card shows the picture. The binary column stays left out (BIN1).

What Learn says (read on 23 December 2026):

- Direct Lake overview, https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview (updated
  17 December 2026), Considerations and limitations, both Direct Lake modes: "The length of string column values is
  limited to 32,764 Unicode characters." and "Binary and GUID semantic types are also unsupported. You must convert
  these data types into strings or other supported data types."
- Data types in Power BI, https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-data-types (updated
  7 October 2026), Text type: "The practical maximum limit for string length is approximately 32,000 Unicode
  characters, based on Power BI's underlying Power Query engine". The two pages disagree by 764 characters; Krusgraph
  takes the lower, 32,000, so a value fits under both.
- Data types in Fabric Data Warehouse, https://learn.microsoft.com/en-us/fabric/data-warehouse/data-types (updated
  1 December 2026): a Delta STRING column is varchar(8000) in a lakehouse's SQL analytics endpoint. A Direct Lake model
  on a materialized lake view reads the Delta table, not the endpoint; a T-SQL query on the endpoint sees the column as
  varchar(8000). How the endpoint treats a longer value is not on that page, and it has not been tried.
- Display images in a table, matrix, or slicer, https://learn.microsoft.com/en-us/power-bi/create-reports/power-bi-images-tables
  (updated 20 November 2026): set the column's Data category to Image URL; "The image needs to be in one of these file
  formats: BMP, JPG, JPEG, GIF, PNG, or SVG." The page speaks of URLs and does not mention data URIs, and it does not
  list WEBP, so Krusgraph does not detect WEBP (founder's decision, 23 December 2026): a WEBP picture is NULL in the
  image column until a live test shows a report draws one. Data URIs have not been tried in Fabric.
- BASE64_ENCODE, https://learn.microsoft.com/en-us/sql/t-sql/functions/base64-encode-transact-sql (updated
  19 October 2026), applies to the SQL analytics endpoint and Warehouse. So a T-SQL view could build the same text, but
  a Direct Lake on OneLake table cannot be based on a (non-materialized) SQL view and Direct Lake on SQL falls back to
  DirectQuery for one (Direct Lake overview), so Krusgraph builds the column in the gold notebook only. create_views
  (T-SQL views) and the silver notebook are not changed.

`data_uri` is the same rule in Python, for tests and for anyone who checks a value by hand.
"""
from __future__ import annotations

import base64
import os

SWITCH = "KRUSGRAPH_BIN2"
LIMIT = 32000                       # characters; the lower of the two Learn limits above
SUFFIX = "_image"
CATEGORY = "ImageUrl"
FORMATS = ("JPEG", "PNG", "GIF", "BMP")             # the Image URL page's list, less SVG (not a binary picture here)
LEARN = {"string_length": "https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview",
         "power_bi_text": "https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-data-types",
         "image_url": "https://learn.microsoft.com/en-us/power-bi/create-reports/power-bi-images-tables",
         "endpoint_types": "https://learn.microsoft.com/en-us/fabric/data-warehouse/data-types"}
# (format, [(position counted from 1, bytes as upper-case hex)]): every part must match
_SIGNATURES = (("jpeg", [(1, "FFD8FF")]), ("png", [(1, "89504E47")]), ("gif", [(1, "47494638")]), ("bmp", [(1, "424D")]))


def on(environ=None) -> bool:
    """True when the operator turned BIN2 on (KRUSGRAPH_BIN2=1, true, yes or on)."""
    return (os.environ if environ is None else environ).get(SWITCH, "0").strip().lower() in {"1", "true", "yes", "on"}


def image_format(value: bytes | None) -> str | None:
    """jpeg, png, gif or bmp from the first bytes; None for anything else (a WEBP picture included)."""
    if not value:
        return None
    b = bytes(value)
    for fmt, parts in _SIGNATURES:
        if all(b[p - 1:p - 1 + len(h) // 2].hex().upper() == h for p, h in parts):
            return fmt
    return None


def uri_length(size: int, fmt: str) -> int:
    """The length of the data URI of `size` bytes: 'data:image/' + fmt + ';base64,' + 4 characters per 3 bytes, rounded up."""
    return 19 + len(fmt) + 4 * ((size + 2) // 3)


def data_uri(value: bytes | None, limit: int = LIMIT) -> str | None:
    """The image column's value: the data URI, or None when the bytes are no recognised picture or the URI would be longer
    than `limit` characters."""
    fmt = image_format(value)
    if fmt is None or uri_length(len(value), fmt) > limit:
        return None
    return f"data:image/{fmt};base64," + base64.b64encode(bytes(value)).decode("ascii")


def spark_sql(column: str, limit: int = LIMIT) -> str:
    """The same rule as one Spark SQL expression over `column` (already quoted, such as f.`Photo`). Spark's base64 may
    break its output into lines of 76 characters (spark.sql.chunkBase64String.enabled); CHAR(13) and CHAR(10) are taken
    out, so the URI is one line either way."""
    x = column

    def match(pos: int, hexa: str) -> str:
        return f"HEX(SUBSTRING({x}, {pos}, {len(hexa) // 2})) = '{hexa}'"
    fmt = "CASE " + " ".join(f"WHEN {' AND '.join(match(p, h) for p, h in parts)} THEN '{f}'" for f, parts in _SIGNATURES) + " END"
    return (f"CASE WHEN 19 + LENGTH({fmt}) + 4 * CEIL(OCTET_LENGTH({x}) / 3) <= {int(limit)} "
            f"THEN CONCAT('data:image/', {fmt}, ';base64,', TRANSLATE(BASE64({x}), CONCAT(CHAR(13), CHAR(10)), '')) END")


def said(columns: list[dict], limit: int = LIMIT) -> str:
    """The dry run's line: which binary columns get an image column, and what is left empty."""
    return ("Binary columns that hold pictures get a text column for Power BI: "
            + ", ".join(f"{c['table']}.{c['column']} -> {c['image']}" for c in columns)
            + f". Values that are not JPEG, PNG, GIF or BMP pictures, or longer than {limit:,} characters as a data URI, "
              "are left empty; larger pictures are left out (splitting one over several columns is a possible later step). "
              "The binary columns themselves stay out of the semantic model.")


def gold_columns(view: dict, binary: set[tuple[str, str]], taken: set[str]) -> tuple[list[dict], list[dict]]:
    """(images, clashes) for one gold view: an image column per binary column the view outputs, named `<as>_image`,
    unless the view already has a column of that name (then a clash, said, and no image column)."""
    images, clashes = [], []
    seen = {n.lower() for n in taken}
    for c in view["columns"]:
        if (c["table"], c["column"].lower()) not in binary:
            continue
        name = f"{c['as']}{SUFFIX}"
        if name.lower() in seen:
            clashes.append({"view": view["name"], "column": c["as"], "image": name,
                            "why": f"{view['name']} already has a column {name}, so no image column is added for {c['as']}"})
            continue
        seen.add(name.lower())
        images.append({"from": c["as"], "table": c["table"], "column": c["column"], "alias": c["alias"], "as": name})
    return images, clashes


def apply_to_gold(s: dict, plan) -> dict:
    """Adds `images` to every gold view that carries a binary column, and the spec's `image_columns`; the spec unchanged
    (the same object) when no view carries one."""
    from . import gold as _gold
    from .direct_lake_columns import is_binary
    binary = {(t.name, c.name.lower()) for t in plan.schema for c in t.columns if is_binary(c.data_type)}
    if not binary:
        return s
    columns, clashes = [], []
    for v in _gold.all_views(s):
        images, clash = gold_columns(v, binary, {c["as"] for c in v["columns"]})
        clashes += clash
        if images:
            v["images"] = images
            columns += [{"table": v["name"], "column": i["from"], "image": i["as"], "source": f"{i['table']}.{i['column']}"} for i in images]
    if not columns and not clashes:
        return s
    out = {"columns": columns, "limit": LIMIT, "formats": list(FORMATS), "where": "the gold notebook (materialized lake views)",
           "said": said(columns) if columns else "", "source": LEARN,
           "not_built": "The silver notebook and T-SQL views (create_views) do not get image columns: a Direct Lake model reads them "
                        "from the gold views."}
    if clashes:
        out["clashes"] = clashes
    s["image_columns"] = out
    return s


def found(plan) -> dict[str, dict[str, str]]:
    """{table: {image column: binary column}}: a text column named `<binary column>_image` next to a binary column of the
    same table, as the gold views carry them; empty when there is none."""
    from .direct_lake_columns import is_binary
    out: dict[str, dict[str, str]] = {}
    for t in plan.schema:
        names = {c.name.lower(): c for c in t.columns}
        for c in t.columns:
            img = names.get(f"{c.name.lower()}{SUFFIX}")
            if is_binary(c.data_type) and img is not None and not is_binary(img.data_type):
                out.setdefault(t.name, {})[img.name] = c.name
    return out


def model_said(images: dict[str, dict[str, str]]) -> str:
    return ("Pictures are shown from text columns with Data category Image URL: "
            + ", ".join(f"{t}.{i}" for t in sorted(images) for i in sorted(images[t]))
            + f". A picture that is not JPEG, PNG, GIF or BMP, or longer than {LIMIT:,} characters as a data URI, is empty.")


def model_summary(images: dict[str, dict[str, str]]) -> dict:
    return {"columns": [{"table": t, "column": i, "from": b} for t in sorted(images) for i, b in sorted(images[t].items())],
            "data_category": CATEGORY, "limit": LIMIT, "said": model_said(images), "source": LEARN["image_url"]}


def readme(images: dict[str, dict[str, str]]) -> list[str]:
    return [f"- **{model_said(images)}** The binary columns stay out of the model; the gold notebook writes the data URIs "
            f"({LEARN['image_url']}; string length {LEARN['string_length']})."]
