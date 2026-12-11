"""MLD (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLD; docs/MULTI-SOURCE.md rules X2 and X3): links between the
schemas of one plan, found by name and key, counted on the rows, decided by a person.

What must hold, on synthetic fixtures with a ground truth (tests/fixtures/cross_schema.py):

- X2 proposes every true link that crosses two schemas by the R1 or R2 shape or the SAP pack, and nothing by the weaker
  R3/R4 shapes; X3 offers Accept exactly for the true links (95 % of the values found, a unique key) and for no planted
  false one; columns of two types are never compared;
- the fixtures of MLA, MLB and MLC (no link crosses their schemas) get no candidate at all;
- one statement per candidate on the one connection, at most MAX_COUNTED, the rest named "not counted";
- in the workload: Check counts them, nothing is accepted by a rule, the API refuses Accept for a finding, and only an
  accepted X3 link is built (the model, the ontology, the views, GraphQL), named `<schema>_<table>`;
- the MCP tools: plan_backend lists the candidates on `a+b`, validate_plan counts them and hands the `confirmed` entry of
  a link that holds; a plan over one schema answers exactly as before (no `cross_schema`).

Nothing is written: the fixture fails any POST, PATCH, PUT or DELETE. Not run in Fabric.
"""
from __future__ import annotations

import json

import pytest
from fixtures import cross_schema as F

from fabric_backend import cross_links as XL, infer, multi_schema, sap_sample, server, workload_api as W
from fabric_backend.dialects import TSQL

ALL = ["silver_notebook", "gold_views", "pipeline", "semantic_model", "graphql", "ontology", "data_agent"]


@pytest.fixture
def ws():
    w = F.Workspace()
    yield w
    w.close()


def _key(c: dict) -> tuple:
    return (c["from"]["table"], tuple(c["from"]["columns"]), c["to"]["table"])


def _measure(w, lakehouse: str, schema: str, limit: int = 100) -> dict:
    s, ex = w.connect(lakehouse, schema)
    return XL.count(infer.plan(s), ex, TSQL, limit=limit)


def accuracy(result: dict, true: set, false: set = frozenset()) -> dict:
    """found / missed / false at X2 (proposed) and at X3 (offered for Accept)."""
    got = {_key(c) for c in result["candidates"]}
    offered = {_key(c) for c in result["candidates"] if (c.get("counts") or {}).get("offer") == "accept"}
    return {"x2": {"found": len(got & true), "missed": len(true - got), "other": len(got - true),
                   "planted_false_proposed": len(got & set(false))},
            "x3": {"found": len(offered & true), "missed": len(true - offered), "false": len(offered - true)}}


# ------------------------------------------------------------------------------------------------ the rules, measured
def test_the_shop_split_over_five_schemas_ground_truth(ws):
    full = _measure(ws, F.SHOP, F.SHOP_SCHEMA)
    r = {**full, "candidates": [c for c in full["candidates"] if c["rule"] != "X4"]}   # MLE's X4 is measured in test_mle_*
    acc = accuracy(r, F.SHOP_TRUE, F.SHOP_FALSE)
    # X2 proposes the 7 true links and the 5 planted look-alikes (legacy twice: orders and audit_log answer to it by name)
    assert acc == {"x2": {"found": 7, "missed": 0, "other": 5, "planted_false_proposed": 4},
                   "x3": {"found": 7, "missed": 0, "false": 0}}
    by = {_key(c): c for c in r["candidates"]}
    assert {k for k, c in by.items() if c["rule"] == "X3"} == F.SHOP_TRUE    # X3 only where it holds; the rest stay X2
    assert by[("sales.tickets", ("contact_id",), "crm.contacts")]["counts"]["not_found_values"] == 3   # orphans counted, still offered
    assert by[("sales.returns", ("supplier_id",), "ops.suppliers")]["counts"]["share_values"] == 1.0   # all found, but
    assert not by[("sales.returns", ("supplier_id",), "ops.suppliers")]["counts"]["unique"]            # the key repeats
    assert by[("sales.shipments", ("werks",), "ops.plants")]["shape"] == "R2"
    assert not set(F.SHOP_WEAK_TRUE) & set(by)                                 # R3/R4/R5 shapes: X4's (round MLE), not X2's
    assert ("sales.tickets", ("code",), "ops.sources") not in by               # MLE: a bare `code` is never matched by R2
    assert {_key(c) for c in r["not_same_type"]} == F.SHOP_NOT_SAME_TYPE      # int against text: never compared
    assert full["queries"] == len(full["candidates"]) == 22 and len(r["candidates"]) == 12   # one statement per candidate


def test_the_sap_demo_split_into_sd_mm_and_fi_finds_the_packs_links_across(ws):
    truth = F.sap_truth()
    r = _measure(ws, F.SAP, F.SAP_SCHEMA)
    acc = accuracy(r, truth)
    assert len(truth) == 20
    assert acc == {"x2": {"found": 20, "missed": 0, "other": 0, "planted_false_proposed": 0},
                   "x3": {"found": 19, "missed": 1, "false": 0}}
    by = {_key(c): c for c in r["candidates"]}
    assert by[("sd.VBAP", ("MANDT", "MATNR"), "mm.MARA")]["counts"]["offer"] == "accept"   # SD and MM in two schemas
    assert all(c["shape"] == "pack" for c in r["candidates"])
    missed = by[("sd.KNVK", ("MANDT", "LIFNR"), "mm.LFA1")]["counts"]
    assert missed["source_filled"] == 0 and "no value" in missed["why_not"][0]      # the demo's KNVK.LIFNR is blank


@pytest.mark.parametrize("name", ["multi_lakehouse sap+crm", "same_name_schemas web+store", "multi_system", "sap_sample sd+mm"])
def test_the_earlier_rounds_fixtures_get_no_candidate(name):
    """Nothing crosses their schemas as a foreign key (MLC's customer numbers are cross_match's): no false candidate."""
    from fixtures import multi_lakehouse as ML, multi_system as MS, same_name_schemas as SN
    if name.startswith("multi_lakehouse"):
        w = ML.Workspace()
        con = w.connect("sales_product_lh")
        s = multi_schema.read(lambda ex, n: w.read_schema("sales_product_lh", n), con, "sap+crm")
    elif name.startswith("same_name"):
        w = SN.Workspace()
        con = SN.Connection(w)
        s = multi_schema.read(lambda ex, n: w.read_schema(n), con, SN.SCHEMA)
    elif name == "multi_system":
        w = MS.Workspace()
        con = MS.Connection(w)
        s = multi_schema.read(lambda ex, n: w.read_schema(n), con, MS.SCHEMA)
    else:
        w, con = None, None
        s = multi_schema.combine([sap_sample.schema(x) for x in sap_sample.SAMPLES])
    try:
        found = XL.candidates(infer.plan(s))
        assert found == {"candidates": [], "not_same_type": []}
    finally:
        if w is not None:
            w.close()


def test_the_name_rules_read_a_tables_own_name_inside_each_schema(ws):
    """K2 and R1 on a combined plan read `customers`, not `crm.customers` (before MLD a combined plan had no K2 key on
    customer_id and so no R1 link inside its schema)."""
    s, _ = ws.connect(F.SHOP, "sales+crm+catalog")
    p = infer.plan(s)
    assert p.keys["crm.customers"] == (["customer_id"], "K2")
    rels = {(r.source, tuple(r.source_cols), r.target, r.rule) for r in p.relationships}
    assert ("crm.addresses", ("customer_id",), "crm.customers", "R1") in rels
    assert not any(multi_schema.part_of(s.schema, r.source) != multi_schema.part_of(s.schema, r.target) for r in p.relationships)


def test_one_statement_per_candidate_capped_and_said(ws):
    s, ex = ws.connect(F.SHOP, F.SHOP_SCHEMA)
    p = infer.plan(s)
    before = len(ex.queries)
    r = XL.count(p, ex, TSQL, limit=3, weak_limit=0)                          # MLE's X4 has a cap of its own
    assert r["queries"] == 3 and len(ex.queries) - before == 3
    nc = [c for c in r["candidates"] if c.get("not_counted")]
    assert len(nc) == len(r["candidates"]) - 3 and "more than 3 candidates" in nc[0]["not_counted"]
    sql = XL.count_sql(r["candidates"][0], s.schema)
    assert "[sales]." in sql and "[crm]." in sql and sql.count("SELECT") >= 8      # both schemas in one statement
    assert XL.MAX_COUNTED == 20


def test_the_threshold_and_the_unique_key():
    k = dict(source_rows=100, source_filled=100, source_values=40, values_found=38, rows_found=95, target_rows=50,
             target_keys=50, target_duplicated=0)
    assert XL.judge(k)["offer"] == "accept"                                  # 95 % of values and rows
    assert XL.judge({**k, "values_found": 37})["offer"] == "finding"         # 92.5 %
    assert XL.judge({**k, "rows_found": 94})["offer"] == "finding"
    assert XL.judge({**k, "target_duplicated": 1})["offer"] == "finding"     # a key on two rows: never
    one = {**k, "source_values": 1, "values_found": 1}
    assert XL.judge(one)["offer"] == "finding" and XL.judge(one, "pack")["offer"] == "accept"
    assert XL.HOLDS == 0.95


def test_nothing_is_accepted_by_a_rule_and_accept_is_refused_where_it_does_not_hold():
    cards = [{"id": "xlink:a.t.c>b.u", "offer": "accept", "rule": "X3"}, {"id": "xlink:a.t.d>b.v", "offer": "finding", "rule": "X2"}]
    items = XL.merge(cards, None)
    assert all(m["review"] == "proposed" for m in items) and XL.accepted(items) == []
    with pytest.raises(XL.LinkDecisionError, match="cannot be accepted"):
        XL.decide(items, [{"item": "xlink:a.t.d>b.v", "review": "accepted"}])
    done = XL.decide(items, [{"item": "xlink:a.t.c>b.u", "review": "accepted"}])
    assert [m["id"] for m in XL.accepted(done)] == ["xlink:a.t.c>b.u"]
    again = XL.merge([{**cards[0], "offer": "finding", "rule": "X2"}, cards[1]], done)   # the rows changed: not built
    assert XL.accepted(again) == [] and "no longer hold" in again[0]["reason"]


# ------------------------------------------------------------------------------------------------ the workload
def _base() -> dict:
    return {"workspace": F.WORKSPACE_ID, "source": F.SHOP, "source_name": F.SHOP, "schema": F.SHOP_SCHEMA}


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    w = F.install(monkeypatch)
    yield w
    w.close()


def _checked() -> dict:
    rv = W.run_review(W.review_request(_base()))
    return W.run_check(W.check_request({**_base(), "review": rv["review"], "max_items": 200}))


def test_check_counts_the_links_and_decide_accepts_only_what_holds(tools):
    c = _checked()
    xl = c["cross_links"]
    assert xl["summary"]["line"] == "Between schemas: 11 links to accept, 11 findings."   # X2/X3 7 and 5, X4 4 and 6 (MLE)
    assert {i for i in xl["accept"]} == {XL.link_id(s, list(cols), t) for s, cols, t in F.SHOP_ALL_TRUE}
    assert xl["accepted"] == [] and all(m["review"] == "proposed" for m in c["review"]["cross_links"])
    card = next(m for m in xl["items"] if m["id"] == "xlink:sales.orders.customer_id>crm.customers")
    assert card["from"]["schema"] == "sales" and card["to"]["schema"] == "crm" and card["rule"] == "X3"
    assert card["line"] == "10 of 10 distinct sales.orders.customer_id values found in crm.customers (100 %), unique key. Accept is offered."
    assert len(card["line"].split()) <= 25
    assert not any("Harbour" in json.dumps(m) for m in xl["items"])        # counts only, never a value
    with pytest.raises(W.BadRequest, match="cannot be accepted"):
        W.run_review(W.review_request({**_base(), "previous": c["review"],
                                       "decisions": [{"item": "xlink:sales.orders.customer_id>legacy.customers", "review": "accepted"}]}))


def test_only_an_accepted_link_is_built_named_schema_table(tools):
    c = _checked()
    outs = [{"kind": k, "name": f"mld_{k}"} for k in ALL]
    plain = W.run_build_many(W.build_request({**_base(), "review": c["review"], "outputs": outs, "dry_run": True}))
    assert plain["cross_links"]["built"] == []
    model = next(x["answer"] for x in plain["outputs"] if x["output"] == "semantic_model")
    assert "fromColumn: sales_orders.customer_id" not in json.dumps(model)
    rid = "xlink:sales.orders.customer_id>crm.customers"
    rv = W.run_review(W.review_request({**_base(), "previous": c["review"], "decisions": [{"item": rid, "review": "accepted"}]}))
    assert [m["id"] for m in XL.accepted(rv["review"]["cross_links"])] == [rid]
    a = W.run_build_many(W.build_request({**_base(), "review": rv["review"], "outputs": outs, "dry_run": True}))
    assert a["cross_links"]["built"] == [rid] and a["cross_links"]["links"] == ["sales_orders.customer_id -> crm_customers"]
    cards = {x["output"]: json.dumps(x["answer"]) for x in a["outputs"]}
    assert not [k for k, x in ((x["output"], x["answer"]) for x in a["outputs"]) if x.get("error")]
    assert "fromColumn: sales_orders.customer_id" in cards["semantic_model"]
    assert "toColumn: crm_customers.customer_id" in cards["semantic_model"]
    assert "sales_orders.customer_id -> crm_customers" in cards["graphql"]
    assert "rule X3" in cards["ontology"] and "SalesOrdersHasCrmCustomers" in cards["ontology"]
    assert "join sales_orders.customer_id -> crm_customers.customer_id: rule X3" in cards["pipeline"]
    assert "sales.customers" not in cards["semantic_model"] and "+" not in json.dumps(a["cross_links"]["links"])
    # Keep it apart again: not built
    back = W.run_review(W.review_request({**_base(), "previous": rv["review"], "decisions": [{"item": rid, "review": "rejected"}]}))
    p = infer.plan(F.Workspace.connect(tools, F.SHOP, F.SHOP_SCHEMA)[0])
    kept, _ = W.apply_review(p, back["review"])
    assert not [r for r in kept.relationships if r.rule == "X3"]
    kept, _ = W.apply_review(p, rv["review"])
    assert [(r.source, r.source_cols, r.target, r.rule) for r in kept.relationships if r.rule == "X3"] == \
        [("sales.orders", ["customer_id"], "crm.customers", "X3")]


def test_a_review_without_links_is_as_before(tools):
    """One schema: no candidate, no `cross_links` in the review, the check or the dry run."""
    base = {**_base(), "schema": "crm"}
    rv = W.run_review(W.review_request(base))
    c = W.run_check(W.check_request({**base, "review": rv["review"], "max_items": 200}))
    assert "cross_links" not in c and "cross_links" not in c["review"]
    a = W.run_build_many(W.build_request({**base, "review": c["review"], "outputs": [{"kind": "semantic_model", "name": "m"}],
                                          "dry_run": True}))
    assert "cross_links" not in a


# ------------------------------------------------------------------------------------------------ the MCP tools
def test_plan_backend_lists_and_validate_plan_counts_and_hands_the_confirmed_entry(tools):
    p = json.loads(server.plan_backend(workspace=F.WORKSPACE, source=F.SHOP, schema=F.SHOP_SCHEMA, detail="summary"))
    xs = p["cross_schema"]
    assert len(xs["candidates"]) == 22 and all("offer" not in c for c in xs["candidates"])
    assert "validate_plan" in xs["hint"]
    v = json.loads(server.validate_plan(workspace=F.WORKSPACE, source=F.SHOP, schema=F.SHOP_SCHEMA, max_items=200))
    holds = [c for c in v["cross_schema"]["candidates"] if c["offer"] == "accept"]
    assert len(holds) == 11 and all(c["confirmed"]["source"].startswith(("sales.", "ops.stock")) for c in holds)
    assert not [c for c in v["cross_schema"]["candidates"] if c["offer"] != "accept" and "confirmed" in c]
    entry = next(c["confirmed"] for c in holds if c["id"] == "xlink:sales.orders.customer_id>crm.customers")
    p2 = json.loads(server.plan_backend(workspace=F.WORKSPACE, source=F.SHOP, schema=F.SHOP_SCHEMA, detail="full",
                                        confirmed=[entry]))
    assert not [c for c in p2["cross_schema"]["candidates"] if c["id"] == "xlink:sales.orders.customer_id>crm.customers"]
    one = json.loads(server.plan_backend(workspace=F.WORKSPACE, source=F.SHOP, schema="sales", detail="summary"))
    assert "cross_schema" not in one
    one = json.loads(server.validate_plan(workspace=F.WORKSPACE, source=F.SHOP, schema="sales"))
    assert "cross_schema" not in one
