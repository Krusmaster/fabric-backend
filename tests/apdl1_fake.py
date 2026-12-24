"""APDL1: the hosted tools on the synthetic multi-system demo (fabric_backend/multi_system_demo.py), so /app's Check has
links between two systems' documents to show. It is wb15_fake.install (the same outer seams: the Fabric REST readers,
the SQL endpoint, the two tokens; every write fails the test) with the lakehouse's schemas and rows swapped for the
demo's four: d365, sfdc, m3 and ebs, ATTACHed on one SQLite connection, read one schema at a time as the platform's
reader reads them (multi_schema.read combines them). Synthetic rows only; nothing reaches Fabric.

`install(monkeypatch, data=None)`, or `swap` after ap1_support.data for the hosted app: `data` is multi_system_demo.sqlite's own (`{schema: {table: (cols, kinds, rows)}}`),
for a world with a company below the bar; by default the demo's seed.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import wb15_fake
from fabric_backend import multi_system_demo, server
from fabric_backend.schema import Schema, Table


def _one(combined: Schema, name: str) -> Schema:
    """One schema of the combined demo, its tables named as the platform's reader names them (no `schema.` prefix)."""
    out = Schema(schema=name)
    for t in combined:
        part, table = t.name.split(".", 1)
        if part.lower() == name.lower():
            out.tables[table] = Table(table, list(t.columns), list(t.keys),
                                      [(list(c), tgt.split(".", 1)[1], list(tc)) for c, tgt, tc in t.foreign_keys],
                                      schema=name, tags=dict(t.tags))
    return out


def install(monkeypatch, data: dict | None = None) -> None:
    wb15_fake.install(monkeypatch)
    swap(monkeypatch, data)


def swap(monkeypatch, data: dict | None = None) -> None:
    """Only the rows and the schemas, on seams wb15_fake (or ap1_support.data, which keeps the session's tokens) set."""
    db = ThreadPoolExecutor(max_workers=1)                  # SQLite answers only in the thread that opened it
    combined, raw = db.submit(multi_system_demo.sqlite, data=data).result()
    names = sorted({t.name.split(".", 1)[0] for t in combined})

    def execute(sql, *a, **k):
        return db.submit(raw, sql, *a, **k).result()
    monkeypatch.setattr(server, "_execute_factory", lambda item, token: execute)
    monkeypatch.setattr(server, "_source_schemas", lambda workspace, source, ctx: [
        {"schema": n, "tables": len(_one(combined, n))} for n in names])
    monkeypatch.setattr(server._fabric.PLATFORM, "read_schema", lambda ex, name: _one(combined, name))
