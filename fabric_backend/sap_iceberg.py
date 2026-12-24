"""The synthetic SAP demo as native Iceberg tables through OneLake's Iceberg REST catalog (round TB2, 11 December 2026).

`fabric-backend sap-demo iceberg` creates the 17 tables of `sap_demo.tables()` (every value made up) as native Iceberg
tables in a lakehouse, through the OneLake table API, the way Learn's PyIceberg sample does; OneLake then generates
Delta metadata for them, so the lakehouse's SQL analytics endpoint, and Krusgraph through it, read them as tables.
Without `--write` it only prints what it would create (a dry run). PyIceberg is not a dependency of Krusgraph: install
it by hand for this command (`pip install "pyiceberg[pyarrow]>=0.12.0" adlfs`, Learn's line). Nothing here has run
against Fabric: the table definitions, the catalog configuration and the order of calls are tested with a fake
catalog (tests/test_tb2_sap_landing.py).

What Microsoft Learn says, read on 11 December 2026 (ms.date of each page):

- "OneLake Iceberg metadata API" (learn.microsoft.com/fabric/onelake/table-apis/iceberg-table-apis-overview, 2026-10-09):
  the endpoint `https://onelake.table.fabric.microsoft.com/iceberg` "for reads, writes, and credential vending";
  operations include Create table and Commit table updates for native Iceberg tables; a data item without schemas has
  "a fixed schema named `dbo`"; one namespace level (the schema). The page marks no preview; the overview
  (.../table-apis-overview, 2026-10-09) marks the "additional table metadata API (preview)" and the "Table read API
  (preview)", not the Iceberg metadata API.
- "Iceberg table API samples" (.../iceberg-table-apis-get-started, 2026-10-09): the PyIceberg sample (PyIceberg 0.12.0):
  `load_catalog(..., uri=<endpoint>, token=<token for https://storage.azure.com/.default>, warehouse="<workspace
  id>/<item id>", header.X-Iceberg-Access-Delegation="vended-credentials")`, `create_table`, `load_table`,
  `load_credentials` for the table's HTTPS location, a FileIO with the vended SAS and the OneLake hosts, `append`.
  The sample ends with `drop_table`, which "deletes the table directory in OneLake"; this command never calls it.
- "Use Iceberg tables with OneLake" (learn.microsoft.com/fabric/onelake/onelake-iceberg-tables, 2026-07-30): Iceberg is
  virtualized as Delta; generating the metadata "can take between 5 seconds and 2 minutes"; equality deletes make the
  conversion fail; column renames are not supported (recreate the table); not supported with private links; not yet in
  Qatar Central and Norway West; a shortcut to an Iceberg table converts when it is "directly under the Tables folder of
  a non-schema-enabled lakehouse". Whether a native table created through the catalog in a schema-enabled lakehouse
  converts the same way is not stated: docs/LIVE-TEST-SAP.md part 0d asks for a lakehouse without schemas first.

    table_specs(prefix, tilde)          -> per table: namespace, name, Iceberg fields (the REST CreateTableRequest shape)
    catalog_config(ws, item, token)     -> the keyword arguments of pyiceberg.catalog.load_catalog, per Learn
    plan(...)                           -> the dry run: what would be created, in which catalog
    run(...)                            -> create and append, table by table; an existing table is skipped, never replaced
"""
from __future__ import annotations

import re
from decimal import Decimal

from . import sap_demo
from .sap_landing import STORAGE_RESOURCE, column_name, token_from_az

ENDPOINT = "https://onelake.table.fabric.microsoft.com/iceberg"
STORAGE_SCOPE = STORAGE_RESOURCE + "/.default"
DELEGATION = {"header.X-Iceberg-Access-Delegation": "vended-credentials"}
DECIMAL = "decimal(15,2)"
STATUS = ("Learn (ms.date 2026-10-09) marks no preview on the Iceberg metadata API and its write operations; it marks the "
          "additional table metadata API and the table read API as preview. Check the page again before a run.")
INSTALL = 'pip install "pyiceberg[pyarrow]>=0.12.0" adlfs'
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def table_specs(prefix: str = "", tilde: bool = False, namespace: str = "dbo", full: bool = False) -> list[dict]:
    """One entry per demo table: the Iceberg identifier and fields (text as string, amounts as decimal(15,2), every
    field optional, ids from 1), with the rows to append."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", namespace):
        raise ValueError("namespace (the lakehouse schema): letters, digits and _ only")
    out = []
    for name, (cols, kinds, rows) in sap_demo.tables(full=full).items():
        fields = [{"id": i, "name": column_name(name, c, tilde), "required": False, "type": "string" if k == "string" else DECIMAL}
                  for i, (c, k) in enumerate(zip(cols, kinds), 1)]
        out.append({"namespace": namespace, "name": prefix + name.lower() if prefix else name, "sap_table": name,
                    "fields": fields, "rows": [tuple(r) for r in rows]})
    return out


def catalog_config(workspace_id: str, item_id: str, token: str | None = None) -> dict:
    """load_catalog's options as Learn's PyIceberg sample sets them. The workspace and the lakehouse by id (GUIDs)."""
    for what, v in (("workspace id", workspace_id), ("lakehouse id", item_id)):
        if not _GUID.fullmatch(v or ""):
            raise ValueError(f"the {what} must be a GUID (it is in the lakehouse's URL in Fabric)")
    cfg = {"uri": ENDPOINT, "warehouse": f"{workspace_id}/{item_id}", **DELEGATION}
    if token:
        cfg["token"] = token
    return cfg


def plan(workspace_id: str, item_id: str, prefix: str = "", tilde: bool = False, namespace: str = "dbo", full: bool = False) -> dict:
    """The dry run: the catalog (without a token) and every table it would create with its row count."""
    specs = table_specs(prefix, tilde, namespace, full)
    return {"dry_run": True, "catalog": catalog_config(workspace_id, item_id), "status": STATUS,
            "tables": [{"identifier": f"{s['namespace']}.{s['name']}", "columns": len(s["fields"]), "rows": len(s["rows"])} for s in specs],
            "next": "nothing was created; run again with --write (needs " + INSTALL + ")"}


def to_arrow(spec: dict):
    """The rows of a spec as a pyarrow table with the spec's types (needs pyarrow)."""
    import pyarrow as pa
    types = [pa.string() if f["type"] == "string" else pa.decimal128(15, 2) for f in spec["fields"]]
    arrays = []
    for i, t in enumerate(types):
        values = [r[i] for r in spec["rows"]]
        if pa.types.is_decimal(t):
            values = [None if v is None else Decimal(str(v)).quantize(Decimal("0.01")) for v in values]
        arrays.append(pa.array(values, type=t))
    return pa.Table.from_arrays(arrays, names=[f["name"] for f in spec["fields"]])


def vend_io(catalog, table, identifier):
    """The table's FileIO with OneLake's vended SAS, as Learn's PyIceberg sample builds it."""
    from urllib.parse import urlsplit

    from pyiceberg.io import load_file_io
    location = urlsplit(table.location())
    if location.scheme not in ("abfs", "abfss") or not location.username or not location.hostname:
        raise ValueError("Expected a OneLake ABFS table location.")
    storage_location = f"https://{location.hostname}/{location.username}{location.path}"
    storage_config = catalog.load_credentials(identifier, storage_location)
    if not any(k.startswith("adls.sas-token.") for k in storage_config):
        raise RuntimeError("OneLake didn't return a matching ADLS SAS credential.")
    table.io = load_file_io({**table.io.properties, **storage_config,
                             "adls.account-name": location.hostname.split(".")[0],
                             "adls.account-host": location.hostname.replace(".dfs.", ".blob.", 1)},
                            location=table.location())
    return table


def run(workspace_id: str, item_id: str, prefix: str = "", tilde: bool = False, namespace: str = "dbo", full: bool = False,
        catalog=None, token_provider=None, arrow=to_arrow, prepare_io=vend_io) -> dict:
    """Create each table and append its rows. A table that exists is skipped and named (never dropped, replaced or
    appended to twice). catalog, arrow and prepare_io are for tests; by default PyIceberg's REST catalog per Learn."""
    specs = table_specs(prefix, tilde, namespace, full)
    if catalog is None:
        try:
            from pyiceberg.catalog import load_catalog
        except ImportError as e:
            raise RuntimeError(f"--write needs PyIceberg, which Krusgraph does not install: {INSTALL}") from e
        token = (token_provider or token_from_az)()
        catalog = load_catalog("onelake_catalog", **catalog_config(workspace_id, item_id, token))
    created, skipped = [], []
    for s in specs:
        ident = (s["namespace"], s["name"])
        if catalog.table_exists(ident):
            skipped.append(".".join(ident))
            continue
        data = arrow(s)
        catalog.create_table(identifier=ident, schema=data.schema)
        table = prepare_io(catalog, catalog.load_table(ident), ident)
        table.append(data)
        created.append({"identifier": ".".join(ident), "rows": len(s["rows"])})
    return {"dry_run": False, "created": created, "skipped_existing": skipped, "status": STATUS,
            "next": "wait 5 seconds to 2 minutes for OneLake's Delta metadata, then read the lakehouse in Krusgraph"}
