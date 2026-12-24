"""MLE (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLE; docs/MULTI-SOURCE.md rule X4): links between the schemas of one
plan whose column name does not resemble the target table (`kund_nr` -> `crm.customers`, `ship_to_id` -> `crm.addresses`),
by the R3, R4 and R5 name shapes read across schemas, counted like X3, decided by a person.

What must hold, on the synthetic fixtures with a ground truth (tests/fixtures/cross_schema.py):

- X4 proposes the four true links MLD missed (an abbreviation, a role name, a synonym, a composite key) and Accept is
  offered for exactly those; none of the planted look-alikes (a status 1-4, a code A-D, two employee tables, a composite of
  `year` + `week`, values not found) is offered;
- precision and recall of what is offered, before (MLD's rules) and after, as in the docs' table;
- the guards: same type, 10 or more distinct values, a unique key, one column holding in two tables offered in neither,
  at most MAX_WEAK statements of its own, at most MAX_TARGETS tables per column, never a column named after its own
  table, never a composite of generic words, never between two pack tables, a bare `code` never matched by R2;
- the earlier fixtures (MLA, MLB, MLC, the SAP demo split) get no X4 candidate;
- the workload and the MCP tools show X4 like X3, and only an accepted X4 link is built, as rule X4.

Nothing is written: the fixture fails any POST, PATCH, PUT or DELETE. Not run in Fabric.
"""
from __future__ import annotations

import json

import pytest
from fixtures import cross_schema as F

from fabric_backend import cross_links as XL, graphs, infer, multi_schema, server, workload_api as W
from fabric_backend.dialects import TSQL


@pytest.fixture
def ws():
    w = F.Workspace()
    yield w
    w.close()


def _key(c: dict) -> tuple:
    return (c["from"]["table"], tuple(c["from"]["columns"]), c["to"]["table"])


def _offered(r: dict) -> set:
    return {_key(c) for c in r["candidates"] if (c.get("counts") or {}).get("offer") == "accept"}


def precision_recall(r: dict, true: set) -> dict:
    off = _offered(r)
    tp = len(off & true)
    return {"offered": len(off), "true": tp, "false": len(off - true),
            "precision": round(tp / len(off), 2) if off else 1.0, "recall": round(tp / len(true), 2) if true else 1.0}


def _count(w, lakehouse: str, schema: str, **kw) -> dict:
    s, ex = w.connect(lakehouse, schema)
    return XL.count(infer.plan(s), ex, TSQL, **{"limit": 100, "weak_limit": 100, **kw})


def _as_mld(monkeypatch):
    """MLD's rules as merged (PR #352): no X4, and only a bare `id` kept from the R2 shape."""
    monkeypatch.setattr(XL, "weak_candidates", lambda p, taken: [])
    monkeypatch.setattr(XL, "GENERIC", {"id"})


# ------------------------------------------------------------------------------------------------ measured
def test_the_shop_before_and_after(ws, monkeypatch):
    after = _count(ws, F.SHOP, F.SHOP_SCHEMA)
    assert precision_recall(after, F.SHOP_ALL_TRUE) == {"offered": 11, "true": 11, "false": 0, "precision": 1.0, "recall": 1.0}
    assert not _offered(after) & F.SHOP_ALL_FALSE
    with monkeypatch.context() as m:
        _as_mld(m)
        before = _count(ws, F.SHOP, F.SHOP_SCHEMA)
    assert precision_recall(before, F.SHOP_ALL_TRUE) == {"offered": 8, "true": 7, "false": 1, "precision": 0.88, "recall": 0.64}
    assert _offered(before) - F.SHOP_ALL_TRUE == {("sales.tickets", ("code",), "ops.sources")}   # the bare `code`, fixed


def test_x4_proposes_the_weaker_names_and_offers_only_the_true_ones(ws):
    r = _count(ws, F.SHOP, F.SHOP_SCHEMA)
    weak = {_key(c): c for c in r["candidates"] if c["rule"] == "X4"}
    assert set(weak) == F.SHOP_WEAK_TRUE | (F.SHOP_WEAK_FALSE - {("sales.tickets", ("code",), "ops.sources"),
                                                                 ("sales.leads", ("year", "week"), "ops.capacity")})
    assert {k for k, c in weak.items() if c["counts"]["offer"] == "accept"} == F.SHOP_WEAK_TRUE
    assert {k: c["shape"] for k, c in weak.items() if k in F.SHOP_WEAK_TRUE} == {
        ("sales.returns", ("prod_id",), "catalog.products"): "R4", ("sales.orders", ("ship_to_id",), "crm.addresses"): "R5",
        ("sales.invoices", ("kund_nr",), "crm.customers"): "R4", ("sales.shipments", ("werks", "product_id"), "ops.stock"): "R3"}
    assert all(c["rule"] == "X4" for c in weak.values())                     # X4 stays X4 when it holds: never read as X3
    assert "synonym table: kund -> customer" in weak[("sales.invoices", ("kund_nr",), "crm.customers")]["why"]
    status = weak[("sales.tickets", ("ticket_status_id",), "ops.status")]["counts"]
    assert status["share_values"] == 1.0 and status["unique"] and status["offer"] == "finding"   # all found, 4 values: no
    assert "10 needed" in status["why_not"][0]
    emp = weak[("sales.leads", ("emp_id",), "crm.employees")]["counts"]
    assert emp["share_values"] == 1.0 and "2 tables" in emp["why_not"][-1]  # two employee tables hold: neither offered
    assert weak[("sales.invoices", ("kund_nr",), "legacy.customers")]["counts"]["share_values"] == 0.0


def test_the_sap_split_and_the_earlier_fixtures_get_no_x4(ws):
    r = _count(ws, F.SAP, F.SAP_SCHEMA)
    assert not [c for c in r["candidates"] if c["rule"] == "X4"]             # between two pack tables the pack has said it all
    assert precision_recall(r, F.sap_truth()) == {"offered": 19, "true": 19, "false": 0, "precision": 1.0, "recall": 0.95}


# ------------------------------------------------------------------------------------------------ the guards
def test_ten_values_for_a_weaker_name_and_the_rest_as_for_x3():
    k = dict(source_rows=100, source_filled=100, source_values=9, values_found=9, rows_found=100, target_rows=50,
             target_keys=50, target_duplicated=0)
    assert XL.judge(k, "R1")["offer"] == "accept"
    for shape in ("R3", "R4", "R5"):
        assert XL.judge(k, shape)["offer"] == "finding"
        assert XL.judge({**k, "source_values": 10, "values_found": 10}, shape)["offer"] == "accept"
        assert XL.judge({**k, "source_values": 10, "values_found": 9}, shape)["offer"] == "finding"     # 90 %
        assert XL.judge({**k, "source_values": 10, "values_found": 10, "target_duplicated": 1}, shape)["offer"] == "finding"
    assert XL.MIN_DISTINCT_WEAK == 10 and XL.MAX_WEAK == 10 and XL.HOLDS == 0.95


def test_x4_has_its_own_cap_after_x2(ws):
    s, ex = ws.connect(F.SHOP, F.SHOP_SCHEMA)
    p = infer.plan(s)
    before = len(ex.queries)
    r = XL.count(p, ex, TSQL, limit=20, weak_limit=3)
    assert r["queries"] == 12 + 3 and len(ex.queries) - before == 15
    nc = [c for c in r["candidates"] if c.get("not_counted")]
    assert len(nc) == 7 and all(c["rule"] == "X4" and "more than 3 weaker-name (X4) candidates" in c["not_counted"] for c in nc)
    r = XL.count(p, ex, TSQL, limit=20, weak_limit=10, budget=14)            # the check's max_items: 14 statements in all
    assert r["queries"] == 14
    ranks = [c["rule"] for c in r["candidates"]]
    assert ranks.index("X4") > max(i for i, x in enumerate(ranks) if x in ("X2", "X3"))   # X2 first, then X4


def test_never_a_generic_composite_a_bare_code_or_a_column_named_after_its_own_table(ws):
    s, _ = ws.connect(F.SHOP, F.SHOP_SCHEMA)
    p = infer.plan(s)
    keys = {_key(c) for c in XL.candidates(p)["candidates"]}
    assert ("sales.leads", ("year", "week"), "ops.capacity") not in keys      # R3 on generic words only: never
    assert ("sales.tickets", ("code",), "ops.sources") not in keys           # a bare `code`: never R2
    assert XL._own(s, "sales.invoices", "invoice_no") and not XL._own(s, "sales.invoices", "kund_nr")


def test_too_many_tables_answer_is_said_not_counted(ws, monkeypatch):
    monkeypatch.setattr(XL, "MAX_TARGETS", 1)
    s, ex = ws.connect(F.SHOP, F.SHOP_SCHEMA)
    r = XL.count(infer.plan(s), ex, TSQL, limit=100, weak_limit=100)
    emp = [c for c in r["candidates"] if c["from"]["column"] == "emp_id"]
    assert len(emp) == 1 and "too many to count" in emp[0]["not_counted"]


def test_types_must_match_for_x4_too(ws):
    from fabric_backend.schema import Column
    s, _ = ws.connect(F.SHOP, F.SHOP_SCHEMA)
    t = s.tables["sales.invoices"]
    t.columns = [Column(c.name, "nvarchar") if c.name == "kund_nr" else c for c in t.columns]
    found = XL.candidates(infer.plan(s))
    assert ("sales.invoices", ("kund_nr",), "crm.customers") in {_key(c) for c in found["not_same_type"]}
    assert ("sales.invoices", ("kund_nr",), "crm.customers") not in {_key(c) for c in found["candidates"]}


def test_an_accepted_x4_is_built_as_x4_with_its_weight():
    assert graphs.CROSS_WEIGHTS["X4"] == 0.7 < graphs.CROSS_WEIGHTS["X3"]
    assert "weaker name" in infer.CROSS_RULES["X4"]


# ------------------------------------------------------------------------------------------------ the workload and the tools
def _base() -> dict:
    return {"workspace": F.WORKSPACE_ID, "source": F.SHOP, "source_name": F.SHOP, "schema": F.SHOP_SCHEMA}


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.setattr(W, "token_scopes", lambda: None)
    w = F.install(monkeypatch)
    yield w
    w.close()


def test_decide_accepts_an_x4_link_and_only_it_is_built_as_x4(tools):
    rv = W.run_review(W.review_request(_base()))
    c = W.run_check(W.check_request({**_base(), "review": rv["review"], "max_items": 200}))
    xl = c["cross_links"]
    assert xl["summary"]["weaker"] == {"candidates": 10, "accept": 4}
    rid = "xlink:sales.invoices.kund_nr>crm.customers"
    card = next(m for m in xl["items"] if m["id"] == rid)
    assert card["rule"] == "X4" and card["shape"] == "R4" and card["offer"] == "accept" and len(card["line"].split()) <= 25
    with pytest.raises(W.BadRequest, match="10 values for a weaker name"):
        W.run_review(W.review_request({**_base(), "previous": c["review"],
                                       "decisions": [{"item": "xlink:sales.tickets.ticket_status_id>ops.status", "review": "accepted"}]}))
    rv = W.run_review(W.review_request({**_base(), "previous": c["review"], "decisions": [{"item": rid, "review": "accepted"}]}))
    outs = [{"kind": k, "name": f"mle_{k}"} for k in ("semantic_model", "ontology", "graphql", "pipeline")]
    a = W.run_build_many(W.build_request({**_base(), "review": rv["review"], "outputs": outs, "dry_run": True}))
    assert a["cross_links"]["built"] == [rid] and "built as rule X4" in a["cross_links"]["line"]
    cards = {x["output"]: json.dumps(x["answer"]) for x in a["outputs"]}
    assert "fromColumn: sales_invoices.kund_nr" in cards["semantic_model"]
    assert "rule X4" in cards["ontology"]
    p = infer.plan(F.Workspace.connect(tools, F.SHOP, F.SHOP_SCHEMA)[0])
    kept, _ = W.apply_review(p, rv["review"])
    assert [(r.source, r.source_cols, r.target, r.rule) for r in kept.relationships if r.rule in ("X3", "X4")] == \
        [("sales.invoices", ["kund_nr"], "crm.customers", "X4")]
    assert multi_schema.is_multi(kept.schema.schema)


def test_plan_backend_lists_x4_and_validate_plan_hands_confirmed_only_where_it_holds(tools):
    p = json.loads(server.plan_backend(workspace=F.WORKSPACE, source=F.SHOP, schema=F.SHOP_SCHEMA, detail="summary"))
    assert sum(1 for c in p["cross_schema"]["candidates"] if c["rule"] == "X4") == 10 and "X4" in p["cross_schema"]["rule"]
    v = json.loads(server.validate_plan(workspace=F.WORKSPACE, source=F.SHOP, schema=F.SHOP_SCHEMA, max_items=200))
    weak = [c for c in v["cross_schema"]["candidates"] if c["rule"] == "X4"]
    assert {c["id"] for c in weak if "confirmed" in c} == {XL.link_id(s, list(cols), t) for s, cols, t in F.SHOP_WEAK_TRUE}
    assert v["cross_schema"]["summary"]["weaker"] == {"candidates": 10, "accept": 4}
