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


def test_order_to_cash_on_the_sample_every_requirement_is_ready_with_row_counts(full):
    f = full["fulfilment"]
    assert f["checked"] is True and f["rule_version"].startswith("IN3-1")
    assert {r["id"]: r["state"] for r in f["requirements"]} == {f"R{i}": "ready" for i in range(1, 6)}
    o = _obj(full)
    assert (o["VBRK"]["rows"], o["VBAK"]["rows"], o["VBAP"]["rows"], o["KNA1"]["rows"], o["VBFA"]["rows"]) == (67, 67, 169, 4, 338)
    assert o["VBRK"]["key"]["state"] == "unique" and o["VBRK"]["key"]["columns"] == ["MANDT", "VBELN"]
    assert o["DD03L"]["rows"] == 160 and o["DD03L"]["key"]["state"] == "no_key"       # counted here: no key in the plan
    assert o["BKPF"]["problems"] == [{"problem": "missing", "says": "has not landed"}]
    assert f["summary"].startswith("5 of 5 requirement(s) ready")
    assert "sap_zorder_ext" in f["landed_not_in_plan"] and "sap_vbrk" not in f["landed_not_in_plan"]


def test_each_gap_names_the_rule_it_blocks(full):
    r = _rule(full)
    assert r["SR3 F3"]["state"] == "blocked"
    assert r["SR3 F3"]["blocked_by"] == ["VBRK landed without BELNR, GJAHR", "BKPF has not landed"]
    assert r["SR4 C2"]["blocked_by"] == ["VBAP landed without PSTYV"] == r["SR4 C3"]["blocked_by"]
    assert {k for k, x in r.items() if x["state"] == "ready"} == {"SR2 D1", "SR2 D2", "SR2 D3", "SR3 F1", "SR4 D4",
                                                                  "SR4 D5", "SR4 C1", "SR4 C4"}


def test_tables_removed_block_the_requirements_and_rules_that_need_them():
    sp = check(sample_tables(drop=("VBFA", "KNA1")))
    req = _req(sp)
    assert req["R3"]["state"] == "blocked" and req["R3"]["blocked_by"] == ["KNA1 has not landed"]
    assert req["R4"]["blocked_by"] == ["VBFA has not landed"] == req["R5"]["blocked_by"]
    assert req["R1"]["state"] == "ready" and req["R2"]["state"] == "ready"
    rules = _rule(sp)
    assert rules["SR3 F1"]["blocked_by"] == ["VBFA has not landed"]
    assert "VBFA has not landed" in rules["SR4 C3"]["blocked_by"]
    assert sp["fulfilment"]["counts"]["requirements"] == {"ready": 2, "blocked": 3, "not_counted": 0, "question": 0}


def _without(t: dict, table: str, column: str) -> dict:
    cols, kinds, rows = t[table]
    k = cols.index(column)
    t[table] = (cols[:k] + cols[k + 1:], kinds[:k] + kinds[k + 1:], [r[:k] + r[k + 1:] for r in rows])
    return t


def test_a_missing_column_blocks_only_the_requirement_that_reads_it():
    sp = check(_without(sample_tables(), "VBRK", "FKDAT"))
    req = _req(sp)
    assert _obj(sp)["VBRK"]["status"] == "partial"
    assert req["R1"]["state"] == "blocked" and req["R1"]["blocked_by"] == ["VBRK landed without FKDAT"]
    assert req["R3"]["state"] == "ready"                                    # revenue per country does not read FKDAT


def test_an_empty_table_blocks():
    t = sample_tables()
    cols, kinds, _ = t["KNA1"]
    t["KNA1"] = (cols, kinds, [])
    sp = check(t)
    assert _obj(sp)["KNA1"]["rows"] == 0
    assert _req(sp)["R3"]["blocked_by"] == ["KNA1 landed with 0 rows"]


def test_a_repeated_key_blocks():
    t = sample_tables()
    cols, kinds, rows = t["VBAK"]
    t["VBAK"] = (cols, kinds, rows + rows[:2])
    sp = check(t)
    key = _obj(sp)["VBAK"]["key"]
    assert key["state"] == "not_unique" and key["duplicates"] == 2
    assert _req(sp)["R2"]["blocked_by"] == ["VBAK 2 row(s) repeat the key MANDT, VBELN"]
    assert _req(sp)["R1"]["state"] == "ready"


def test_names_with_a_system_prefix_are_found_and_said():
    sp = check(prefix="P01_")
    o = _obj(sp)
    assert o["VBRK"]["found_as"] == "P01_vbrk" and o["VBRK"]["name"] == "found as P01_vbrk"
    assert all(_req(sp)[f"R{i}"]["state"] == "ready" for i in range(1, 6))


def test_rows_that_point_at_nothing_are_a_warning_on_the_requirements_that_use_the_link():
    t = sample_tables()
    cols, kinds, rows = t["VBAP"]
    orphan = list(rows[0])
    orphan[cols.index("VBELN")] = "0000099999"
    t["VBAP"] = (cols, kinds, rows + [tuple(orphan)])
    req = _req(check(t))
    assert req["R2"]["state"] == "ready" and req["R2"]["warnings"] == ["1 row(s) of VBAP point at no VBAK row (MANDT, VBELN)"]
    assert "warnings" not in req["R5"]                                     # R5 reads VBAP and VBFA, not the VBAK link


def test_the_shop_a_non_sap_list():
    con = sqlite_with_seed()
    p = plan(seed.schema("shop"))
    v = evidence.validate(p, _sqlite_execute(con), max_items=200)
    sp = source_plan.fulfil(source_plan.build("- Number of orders per customer\n- Unpaid invoices", None, p), None, p, v)
    req = _req(sp)
    assert req["R1"]["state"] == "ready" and req["R1"]["needs"] == ["customers", "orders"]
    assert req["R2"]["state"] == "blocked" and any("open_item" in x for x in req["R2"]["blocked_by"])
    assert sp["fulfilment"]["rules"] == [] and sp["fulfilment"]["landed_not_in_plan"] == []


def test_without_counts_nothing_is_ready_and_the_check_is_deterministic(full):
    s, execute = sap_demo36.sqlite(data=sample_tables())
    p = plan(s, declared=execute)
    sp = source_plan.fulfil(source_plan.build(O2C, s, p), s, p, None)
    assert sp["fulfilment"]["checked"] is False
    assert {r["state"] for r in sp["fulfilment"]["requirements"]} == {"not_counted"}
    assert source_plan.dumps(check()) == source_plan.dumps(full)
    assert full["fulfilment"] != {"checked": False}


def test_the_answer_holds_counts_and_names_only(full):
    text = source_plan.dumps(full)
    for value in ("Demo Customer", "example.com", "Demo Street"):         # the sample's made-up row values
        assert value not in text


def test_the_tool_checks_the_source_plan_when_it_counts():
    fn = getattr(server.requirements_draft, "fn", server.requirements_draft)
    a = json.loads(fn(requirements=O2C, sample=True, source_plan=True))
    f = a["source_plan"]["fulfilment"]
    assert f["checked"] is True and {r["id"]: r["state"] for r in f["requirements"]}["R1"] == "ready"
    b = json.loads(fn(requirements=O2C, sample=True, source_plan=True, validate=False))
    assert b["source_plan"]["fulfilment"] == {"checked": False}
