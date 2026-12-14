"""IN3 (13 December 2026): the fulfilment check, the source plan against what plan_backend and validate_plan see.

Written 13 December 2026 by round IN3. Synthetic data only: the CSV sample in examples/sap_demo36 with its rules/
folder in SQLite (loaded as tests/test_in2_source_plan.py loads it), and the synthetic shop. Planted cases, each on a
copy of the sample: a table removed, a column removed, an empty table, a repeated key, names with a system prefix.
Counts only: no row value is read into the answer.
"""
from __future__ import annotations

import json

import pytest

from fabric_backend import evidence, sap_demo36, seed, server, source_plan
from fabric_backend.infer import plan
from fabric_backend.platforms.local import _sqlite_execute
from test_answer_query import sqlite_with_seed
from test_in2_source_plan import O2C, sample_tables


def check(data=None, prefix="sap_", text=O2C):
    s, execute = sap_demo36.sqlite(data=data if data is not None else sample_tables(), prefix=prefix)
    p = plan(s, declared=execute)
    v = evidence.validate(p, execute, max_items=200)
    return source_plan.fulfil(source_plan.build(text, s, p), s, p, v, execute)


def _req(sp: dict) -> dict:
    return {r["id"]: r for r in sp["fulfilment"]["requirements"]}


def _rule(sp: dict) -> dict:
    return {r["rule"]: r for r in sp["fulfilment"]["rules"]}


def _obj(sp: dict) -> dict:
    return {o["id"]: o for o in sp["fulfilment"]["objects"]}


@pytest.fixture(scope="module")
def full():
    return check()


def _without(t: dict, table: str, column: str) -> dict:
    cols, kinds, rows = t[table]
    k = cols.index(column)
    t[table] = (cols[:k] + cols[k + 1:], kinds[:k] + kinds[k + 1:], [r[:k] + r[k + 1:] for r in rows])
    return t


def test_the_shop_a_non_sap_list():
    con = sqlite_with_seed()
    p = plan(seed.schema("shop"))
    v = evidence.validate(p, _sqlite_execute(con), max_items=200)
    sp = source_plan.fulfil(source_plan.build("- Number of orders per customer\n- Unpaid invoices", None, p), None, p, v)
    req = _req(sp)
    assert req["R1"]["state"] == "ready" and req["R1"]["needs"] == ["customers", "orders"]
    assert req["R2"]["state"] == "blocked" and any("open_item" in x for x in req["R2"]["blocked_by"])
    assert sp["fulfilment"]["rules"] == [] and sp["fulfilment"]["landed_not_in_plan"] == []


def test_the_answer_holds_counts_and_names_only(full):
    text = source_plan.dumps(full)
    for value in ("Demo Customer", "example.com", "Demo Street"):         # the sample's made-up row values
        assert value not in text
