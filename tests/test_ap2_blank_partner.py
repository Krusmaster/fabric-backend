"""AP2 (18 Nov 2026): SAP's blank partner field is no reference, not an orphan.

Found in the live demo run of sap_lt1_pipeline (schema sap_silver): the silver notebook quarantined 5 rows of sap_vbpa
because KUNNR or PARNR was blank ('') and so found no row in sap_kna1 / sap_knvk. In SAP a blank partner field means
"not applicable for this partner function". validate_plan already counted a blank as no value for SAP pack links; the
silver notebook, its in-memory simulation and the pipeline's check notebook now do the same, and a value of zeros only
counts as none too where the SAP pack marks the relationship "optional". The real orphan stays caught: the item of order
0000000009, which has no header in sap_vbak, is still quarantined.
"""
from __future__ import annotations

import sqlite3

from fabric_backend import evidence, pipeline, sap_demo, sap_pack, silver
from fabric_backend.infer import plan
from fabric_backend.schema import Schema

INFO = dict(workspace_id="11111111-1111-1111-1111-111111111111", item_id="lh-1", item_name="demo_lh", item_kind="Lakehouse",
            schema="sap", schemas_enabled=True)
VBAP_ORPHAN = "MANDT, VBELN has no row in sap_vbak (sap_vbap.MANDT = sap_vbak.MANDT and sap_vbap.VBELN = sap_vbak.VBELN)"


def _tables(extra_vbpa: list[tuple] = ()) -> dict:
    t = sap_demo.tables()
    cols, kinds, rows = t["VBPA"]
    t["VBPA"] = (cols, kinds, list(rows) + list(extra_vbpa))
    return t


def _sqlite(tables: dict, schema: str = "sap"):
    """The demo rows in SQLite (as sap_demo.sqlite, with rows added): (Schema, execute, connection)."""
    con = sqlite3.connect(":memory:")
    con.execute(f"ATTACH DATABASE ':memory:' AS {schema}")
    info = []
    for name, (cols, kinds, rows) in tables.items():
        t = "sap_" + name.lower()
        con.execute(f"CREATE TABLE {schema}.[{t}] ({', '.join(f'[{c}]' for c in cols)})")
        con.executemany(f"INSERT INTO {schema}.[{t}] VALUES ({','.join('?' * len(cols))})", rows)
        info += [(schema, t, c, "decimal" if k != "string" else "nvarchar", i) for i, (c, k) in enumerate(zip(cols, kinds), 1)]

    def execute(sql: str):
        from fabric_backend.dialects import sqlite_sql
        cur = con.execute(sqlite_sql(sql))
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    return Schema.from_information_schema(info, schema=schema), execute, con


def _rows(tables: dict) -> dict[str, list[dict]]:
    return {"sap_" + n.lower(): [dict(zip(cols, r)) for r in rows] for n, (cols, kinds, rows) in tables.items()}


def test_the_relationship_sql_leaves_out_zeros_only_where_asked():
    plain = evidence.relationship_sql("sap", "sap_vbpa", ["MANDT", "KUNNR"], "sap_kna1", ["MANDT", "KUNNR"], blank_is_none=True)
    marked = evidence.relationship_sql("sap", "sap_vbpa", ["MANDT", "KUNNR"], "sap_kna1", ["MANDT", "KUNNR"], blank_is_none=True,
                                       initial=["KUNNR"])
    assert "REPLACE" not in plain and "REPLACE(LTRIM(RTRIM(s.[KUNNR])), '0', '') <> ''" in marked
