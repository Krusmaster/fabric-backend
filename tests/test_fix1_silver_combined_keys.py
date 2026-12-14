"""FIX1: a plan made on Krusgraph's own silver layer reads the silver step's combined key columns back.

The silver step (silver.spec, combined_keys.columns) writes one text column per composite key and per composite link
(MANDT + KUNNR -> MANDT_KUNNR_key). A plan made on that silver schema saw those columns as references nobody pointed at.
combined_keys.read now takes a table's combined key column as its key and a carried link's combined column as a
one-column link to it, with the same rule, also where the pack maps different names (LIKP.KUNAG -> KNA1.KUNNR).

The fixture is generated from the generator: the synthetic SAP sample (fabric_backend/sap_sample.py, SAP-shaped, not
SAP data) is planned, silver.spec says which combined columns each silver table gets, and the silver tables are the
sample's tables with those columns, named `sap_<table>` in a schema `sap_silver`, their values made by
combined_keys.value (the same value the notebook's expression gives)."""
from __future__ import annotations

import sqlite3

import pytest

from fabric_backend import combined_keys as ck, coverage, evidence, multi_schema, sap_sample, seed, silver
from fabric_backend.infer import plan
from fabric_backend.platforms.local import _sqlite_execute
from fabric_backend.schema import Column, Schema, Table

SILVER = "sap_silver"
INFO = {"item_name": "lh", "item_kind": "Lakehouse", "item_id": "i", "workspace_id": "w", "schema": "sap_sd"}


def _silver(drop: tuple[str, ...] = (), extra: dict | None = None):
    """(schema, rows) of the silver tables the silver step writes for the sap_sd sample."""
    source = plan(sap_sample.schema("sap_sd"))
    spec = silver.spec(source, INFO, silver_schema=SILVER)
    combined = {t["table"]: t.get("combined", []) for t in spec["tables"]}
    raw = sap_sample.rows("sap_sd")
    s = Schema(schema=SILVER)
    rows: dict[str, tuple[list[str], list[tuple]]] = {}
    for t in source.schema:
        if t.name in drop:
            continue
        name = f"sap_{t.name.lower()}"
        cols = list(t.columns) + [Column(c["name"], "string") for c in combined.get(t.name, [])]
        cols += [Column(n, ty) for n, ty in (extra or {}).get(t.name, [])]
        s.tables[name] = Table(name, cols, schema=SILVER)
        data = []
        for r in raw.get(t.name, []):
            d = dict(zip(t.column_names, r))
            data.append(tuple(list(r) + [ck.value(d, c["columns"]) for c in combined.get(t.name, [])]
                              + [None for _ in (extra or {}).get(t.name, [])]))
        rows[name] = ([c.name for c in cols], data)
    return s, rows


def _db(rows):
    con = sqlite3.connect(":memory:")
    con.execute(f"ATTACH DATABASE ':memory:' AS [{SILVER}]")
    for name, (cols, data) in rows.items():
        con.execute(f"CREATE TABLE [{SILVER}].[{name}] ({', '.join(f'[{c}] TEXT' for c in cols)})")
        con.executemany(f"INSERT INTO [{SILVER}].[{name}] VALUES ({','.join('?' * len(cols))})",
                        [tuple(v.isoformat() if hasattr(v, "isoformat") else v for v in r) for r in data])
    return con


def _links(p):
    return {(r.source, tuple(r.source_cols), r.target, tuple(r.target_cols), r.rule) for r in p.relationships}


@pytest.fixture(scope="module")
def silver_plan():
    s, rows = _silver()
    return plan(s), rows


def test_plans_without_combined_columns_are_unchanged():
    for sample in ("sap_sd", "sap_mm"):
        p = plan(sap_sample.schema(sample))
        assert p.combined_read == {}
        assert all(len(k[0]) > 1 for k in p.keys.values())
        assert not any(c.endswith("_key") for r in p.relationships for c in r.source_cols)
    shop = plan(seed.schema("shop"))
    assert shop.combined_read == {}
