# 21 December 2026, round DL2.
"""Round DL2: the bridge of an accepted document link (gold.link_*) in the semantic model on the gold views.

The bridge is a table with no measure; it relates many to one to each document view it links, the filter one way only
(from the document into the bridge, crossFilteringBehavior: oneDirection), never one document to the other. A
composite ERP key (M3's CONO + ORNO) is one column of the bridge (to_key) in combined_keys' form. The model's measures
are the same with and without the bridge, so no amount is summed twice through it. verify_build reads the bridges back
(document_links.readback). Synthetic rows only; nothing runs against Fabric."""
from __future__ import annotations

import re
import sqlite3

import pytest
from fixtures import multi_system as F
from test_dl1_document_links import BASE, D1_ORDER, _accepted_demo, _lite, counted  # noqa: F401  (fixture)

from fabric_backend import combined_keys as CK
from fabric_backend import document_links as L
from fabric_backend import semantic_model as SM
from fabric_backend import server as S
from fabric_backend import workload_api as W
from fabric_backend.schema import Column, Table

BRIDGE = "link_sfdc_order_m3_order"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    monkeypatch.setattr(S, "MAX_RESULT_CHARS", 10_000_000)                    # every part of the model, none omitted
    F.install(monkeypatch)
    yield
    assert F.WRITES == []


def _model(accept: bool) -> dict:
    rv = W.run_review(W.review_request(BASE))
    c = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))
    rv = W.run_review(W.review_request({**BASE, "previous": c["review"],
                                        "decisions": [{"item": D1_ORDER, "review": "accepted"}] if accept else []}))
    outs = [{"kind": "gold_views", "name": "g"}, {"kind": "semantic_model", "name": "m"}]
    d = W.run_build_many(W.build_request({**BASE, "review": rv["review"], "outputs": outs, "dry_run": True}))
    return next(o["answer"] for o in d["outputs"] if o["output"] == "semantic_model")


def _rels(tmdl: str) -> list[dict]:
    out = []
    for block in tmdl.split("relationship ")[1:]:
        f = re.search(r"fromColumn: (\S+)\.(\S+)", block)
        t = re.search(r"toColumn: (\S+)\.(\S+)", block)
        out.append({"from": f.group(1), "from_col": f.group(2), "to": t.group(1), "active": "isActive: false" not in block,
                    "one_way": "crossFilteringBehavior: oneDirection" in block, "both": "bothDirections" in block})
    return out


@pytest.fixture
def both(api):
    return _model(False), _model(True)


def test_the_bridge_is_a_table_of_the_model_on_gold_with_no_measure_and_nothing_summed(both):
    _, m = both
    t = m["parts"][f"definition/tables/{BRIDGE}.tmdl"]
    assert "\tmeasure " not in t                                               # no measure on the bridge
    assert t.count("\tcolumn ") == len(L.bridge_columns(_accepted_demo_like()))
    assert set(re.findall(r"summarizeBy: (\w+)", t)) == {"none"}              # no column is summed by default
    assert f"entityName: {BRIDGE}" in t and "schemaName: gold" in t and "Krusgraph_Role = bridge" in t
    assert f"ref table {BRIDGE}" in m["parts"]["definition/model.tmdl"]
    b = m["summary"]["bridges"]
    assert b["tables"] == [BRIDGE] and b["measures"] == []
    assert not [x for x in m["summary"]["measures"] if x["table"] == BRIDGE]
    assert m["document_links"]["bridges"] == [BRIDGE] and m["document_links"]["measures"] == []


def _accepted_demo_like() -> dict:
    return {"from": {"key": ["Id"]}, "to": {"key": ["CONO", "ORNO"]}}


def test_each_bridge_relationship_is_many_to_one_and_filters_one_way_from_the_document(both):
    _, m = both
    rels = _rels(m["parts"]["definition/relationships.tmdl"])
    mine = [r for r in rels if BRIDGE in (r["from"], r["to"])]
    # CK1: the rows give OOHEAD its key (K6, CONO + ORNO) and R6 links OOLINE to it, so OOHEAD is a gold view of the
    # model and the M3 side relates on to_key, the composite key in combined_keys' form, onto OOHEAD's combined column
    assert mine == [{"from": BRIDGE, "from_col": "from_Id", "to": "sfdc_Order", "active": True, "one_way": True, "both": False},
                    {"from": BRIDGE, "from_col": "to_key", "to": "m3_OOHEAD", "active": True, "one_way": True, "both": False}]
    assert not [r for r in rels if r["both"]]                                  # nothing in the model filters both ways
    assert {r["cross_filter"] for r in m["summary"]["bridges"]["relationships"]} == {"oneDirection"}
    m3 = next(r for r in m["summary"]["bridges"]["relationships"] if r["target"] == "m3_OOHEAD")
    assert (m3["column"], m3["target_column"]) == ("to_key", CK.column_name(["CONO", "ORNO"]))
    assert m["summary"]["bridges"]["not_related"] == []
    assert "## Document links (DL2)" in m["parts"]["README.generated.md"]


def test_no_amount_is_summed_twice_the_model_is_the_same_but_for_the_bridge(both):
    before, after = both
    assert after["summary"]["measures"] == before["summary"]["measures"]        # every measure, the same DAX
    rb = _rels(before["parts"]["definition/relationships.tmdl"])
    ra = _rels(after["parts"]["definition/relationships.tmdl"])
    assert [r for r in ra if BRIDGE not in (r["from"], r["to"])] == rb          # nothing else related or deactivated
    docs = {"sfdc_Order", "m3_OOHEAD"}
    assert not [r for r in ra if {r["from"], r["to"]} <= docs]                 # never one document to the other
    pre = {k: v for k, v in before["summary"]["roles"].items()}
    assert {k: v for k, v in after["summary"]["roles"].items() if k != BRIDGE} == pre
    assert after["summary"]["roles"][BRIDGE] == "bridge"


def test_through_the_bridge_each_order_amount_is_summed_once_on_the_rows(counted):  # noqa: F811
    _, ex, _ = counted
    acc = _accepted_demo(counted)
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for _, sql in L.build_spec(acc)["statements"]:
        con.execute(_lite(sql))
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(f"SELECT * FROM gold.{BRIDGE}")]
    con.row_factory = None
    # the composite key is one column, the value the silver step writes for CONO + ORNO (CONO_ORNO_key)
    assert all(r["to_key"] == CK.value({"CONO": r["to_CONO"], "ORNO": r["to_ORNO"]}, ["CONO", "ORNO"]) for r in rows)
    assert all(r["from_key"] == str(r["from_Id"]) for r in rows)
    assert len({r["from_Id"] for r in rows}) == len(rows)                     # many to one onto Salesforce's Id holds
    # A filter on an M3 order reaches the bridge, and from the bridge its Salesforce orders (the way a person would
    # join it in SQL): summed per M3 order and added up, each Salesforce amount counts once.
    per_m3 = con.execute(f"SELECT l.to_key, SUM(o.TotalAmount) FROM gold.{BRIDGE} AS l JOIN sfdc.[Order] AS o ON o.Id = l.from_Id "
                         "GROUP BY l.to_key").fetchall()
    linked = con.execute(f"SELECT SUM(TotalAmount) FROM sfdc.[Order] WHERE Id IN (SELECT from_Id FROM gold.{BRIDGE})").fetchone()[0]
    assert round(sum(v for _, v in per_m3), 2) == round(linked, 2)
    total = con.execute("SELECT SUM(TotalAmount) FROM sfdc.[Order]").fetchone()[0]
    assert linked <= total                                                     # the bridge adds no amount


def _toy(m3_key_in_view: bool = True):
    """A small plan on gold: sfdc_Order (key Id) and m3_OOHEAD (key CONO + ORNO, its view carries CONO_ORNO_key)."""
    from fabric_backend.infer import Plan
    from fabric_backend.schema import Schema
    cols = [Column("CONO", "int"), Column("ORNO", "string")] + ([Column("CONO_ORNO_key", "string")] if m3_key_in_view else [])
    src = Schema({"sfdc_Order": Table("sfdc_Order", [Column("Id", "string"), Column("TotalAmount", "decimal(18,2)")], schema="sfdc+m3"),
                  "m3_OOHEAD": Table("m3_OOHEAD", [Column("CONO", "int"), Column("ORNO", "string")], schema="sfdc+m3")},
                 schema="sfdc+m3")
    plan = Plan(src, keys={"sfdc_Order": (["Id"], "K0"), "m3_OOHEAD": (["CONO", "ORNO"], "pack")}, relationships=[])
    tables = {"sfdc_Order": Table("sfdc_Order", src["sfdc_Order"].columns, schema="gold"),
              "m3_OOHEAD": Table("m3_OOHEAD", cols, schema="gold")}
    kinds = {"sfdc_Order": "fact", "m3_OOHEAD": "fact"}
    keys = {"sfdc_Order": (["Id"], "K0")}
    if m3_key_in_view:
        keys["m3_OOHEAD"] = (["CONO_ORNO_key"], "pack")
    acc = [{"id": D1_ORDER, "rule": "D1", "review": "accepted", "offer": "accept", "norm": "S1",
            "from": {"schema": "sfdc", "table": "sfdc.Order", "concept": "order", "key": ["Id"], "column": "OrderReferenceNumber"},
            "to": {"schema": "m3", "table": "m3.OOHEAD", "concept": "order", "key": ["CONO", "ORNO"], "column": "ORNO",
                   "company": "CONO"}}]
    return plan, tables, kinds, keys, L.build_spec(acc)


def test_the_composite_m3_key_relates_on_one_bridge_column_onto_the_combined_key():
    plan, tables, kinds, keys, dl = _toy()
    b = SM._bridge_tables(dl, plan, tables, kinds, keys, lambda t: "", "gold")
    got = [(r.source, r.source_cols, r.target, r.target_cols) for r in b["relationships"]]
    assert got == [(BRIDGE, ["from_Id"], "sfdc_Order", ["Id"]), (BRIDGE, ["to_key"], "m3_OOHEAD", ["CONO_ORNO_key"])]
    assert kinds[BRIDGE] == "bridge" and BRIDGE not in keys                     # the bridge is never a one side
    assert {c.name: c.data_type for c in tables[BRIDGE].columns}["to_CONO"] == "int"
    assert b["not_related"] == []


def test_a_second_route_makes_the_bridge_relationship_inactive_with_the_reason():
    plan, tables, kinds, keys, dl = _toy()
    b = SM._bridge_tables(dl, plan, tables, kinds, keys, lambda t: "", "gold")
    lines: list[str] = []
    date_rels = [{"fact": "sfdc_Order", "active": True}, {"fact": "m3_OOHEAD", "active": True}]
    out = SM._bridge_relationships({"bridges": b}, "m", [], date_rels, "Calendar", lines)
    assert [x["active"] for x in out] == [True, False]                         # the calendar would reach the bridge twice
    assert "one active path between two tables" in out[1]["why"]
    text = "\n".join(lines)
    assert text.count("crossFilteringBehavior: oneDirection") == 2 and text.count("isActive: false") == 1


def test_a_side_without_a_key_in_the_model_is_said_not_related():
    plan, tables, kinds, keys, dl = _toy(m3_key_in_view=False)
    b = SM._bridge_tables(dl, plan, tables, kinds, keys, lambda t: "", "gold")
    assert [r.target for r in b["relationships"]] == ["sfdc_Order"]
    assert b["not_related"] == [{"bridge": BRIDGE, "side": "to", "table": "m3_OOHEAD",
                                 "why": "m3_OOHEAD has no key in the model (the plan has no key CONO+ORNO for it)"}]
    unchecked = SM._bridge_tables(_toy()[4], *(_toy()[:4]), lambda t: "the key of x was not counted" if t == "sfdc_Order" else "", "gold")
    assert unchecked["not_related"][0]["why"] == "the key of x was not counted"   # a key the rows did not prove is no one side


def test_the_source_model_leaves_the_bridge_out_and_the_note_says_so():
    assert "The model on the source tables leaves the bridge out" in L.MODEL_NOTE
    note = L.model_note([{"id": "x", "from": {"schema": "sfdc", "table": "sfdc.Order", "concept": "order"},
                          "to": {"schema": "m3", "table": "m3.OOHEAD", "concept": "order"}}])
    assert note["in_model"] == "on_gold" and note["measures"] == [] and note["fact_to_fact"] == [] and note["cross_filter"] == "oneDirection"


# ------------------------------------------------------------------------------------------------ verify_build
def _exec(con):
    def run(sql: str):
        sql = sql.replace("COUNT_BIG(", "COUNT(")
        cur = con.execute(sql)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    return run


def test_verify_reads_the_bridges_back_and_counts_the_checks_again(counted):  # noqa: F811
    _, ex, _ = counted
    acc = _accepted_demo(counted)
    con = sqlite3.connect(":memory:")
    for x in ("gold", "sfdc"):
        con.execute(f"ATTACH DATABASE ':memory:' AS {x}")
    assert L.readback(acc, _exec(con))["state"] == "not_checked"               # not built yet: said, nothing compared
    con.execute("CREATE TABLE sfdc.[Order] (Id)")
    con.executemany("INSERT INTO sfdc.[Order] VALUES (?)", [(str(i),) for i in range(3)])
    con.execute(f"CREATE TABLE gold.{BRIDGE} (from_key, to_key)")
    con.executemany(f"INSERT INTO gold.{BRIDGE} VALUES (?, ?)", [("0", "a"), ("1", "a")])
    got = L.readback(acc, _exec(con))
    assert got == {"state": "verified", "differences": [], "counts": {BRIDGE: 2}}
    con.execute(f"INSERT INTO gold.{BRIDGE} VALUES ('1', 'b')")
    got = L.readback(acc, _exec(con))
    assert got["state"] == "differs" and got["differences"] == [f"{BRIDGE}: a sfdc.Order row is in the bridge more than once (1)"]


def test_the_workload_verify_carries_the_accepted_links(api, monkeypatch):
    rv = W.run_review(W.review_request(BASE))
    c = W.run_check(W.check_request({**BASE, "review": rv["review"], "max_items": 200}))
    rv = W.run_review(W.review_request({**BASE, "previous": c["review"], "decisions": [{"item": D1_ORDER, "review": "accepted"}]}))
    seen = {}

    def fake(*a, **k):
        seen["links"] = S.DOCUMENT_LINKS.get()
        return {"lines": [], "summary": "", "counts": {}, "next_steps": []}
    monkeypatch.setattr(S, "_verify_built", fake)
    created = [{"type": "SemanticModel", "id": "00000000-0000-0000-0000-000000000001", "name": "m", "workspace": F.WORKSPACE_ID,
                "output": "semantic_model"}]
    try:
        W.run_verify(W.verify_request({**BASE, "review": rv["review"], "created": created}))
    except Exception:                                                          # noqa: BLE001 - only what reached the verifier counts
        pass
    assert [m["id"] for m in seen["links"]["links"]] == [D1_ORDER]
    assert S.DOCUMENT_LINKS.get() is None                                      # reset after the call
