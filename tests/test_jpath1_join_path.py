"""Round JPATH1: join_path walks conditional pack links (and says so), never offers a fan-out path where a held-back
link is the real one, says when equally short paths mean different things (role= picks one), and answers in less
text; plan_backend's summary carries data_products as names and counts, and a cut answer keeps as many items as fit.
The cases are the ones examples/graph_map_measure found (sap-12, sap-13, sap-15, sap-16, sap-20, mill-04, sap-10)."""
from __future__ import annotations

import json

import pytest

from fabric_backend import compact, mill, paths, sap_demo, seed, server
from fabric_backend.infer import ExtendedRelationship, plan
from fabric_backend.schema import Schema


@pytest.fixture(scope="module")
def sap():
    s, _execute = sap_demo.sqlite()
    return plan(s)


@pytest.fixture(scope="module")
def mill_plan():
    src = mill.source()
    try:
        return plan(src.schema)
    finally:
        src.close()


def _on(p: dict) -> list[list[str]]:
    return [s["on"] for s in p["steps"]]


# ------------------------------------------------------------------ 1. conditional links ----------------------------

def test_a_conditional_address_link_is_walked_named_and_in_the_sql(sap):
    out = paths.join_path(sap, "sap_kna1", "sap_adrc")
    first = out["paths"][0]
    assert first["tables"] == ["sap_kna1", "sap_adrc"] and first["conditional"] is True
    step = first["steps"][0]
    assert step["on"] == ["MANDT = CLIENT", "ADRNR = ADDRNUMBER"]
    assert "valid on the date of the call" in step["conditional"] and "NATION" in step["conditional"]
    assert any("BETWEEN sap_adrc.DATE_FROM AND sap_adrc.DATE_TO" in x for x in step["and"])
    on = first["sql"].split("\nJOIN ", 1)[1]
    assert "BETWEEN t1.[DATE_FROM] AND t1.[DATE_TO]" in on and "t1.[NATION]" in on
    assert "conditional" in out["note"] and "suggestions" not in out
    assert out["safest"]["same_as"] == "paths[0]"                # no key join connects them


def test_conditional_links_carry_the_e_mail_and_the_document_flow(sap):
    assert _on(paths.join_path(sap, "sap_adr6", "sap_adrc")["paths"][0]) == [["CLIENT = CLIENT", "ADDRNUMBER = ADDRNUMBER", "DATE_FROM = DATE_FROM"]]
    two = paths.join_path(sap, "sap_adr6", "sap_kna1")["paths"][0]
    assert two["tables"] == ["sap_adr6", "sap_adrc", "sap_kna1"] and two["steps"][1]["direction"] == "one-to-many"
    flow = paths.join_path(sap, "sap_vbfa", "sap_vbap")["paths"][0]
    assert _on(flow) == [["MANDT = MANDT", "VBELV = VBELN", "POSNV = POSNR"]]
    assert "VBTYP_V" in flow["steps"][0]["conditional"] and "t0.[VBTYP_V] IN ('A'" in flow["sql"]


def test_a_conditional_link_ranks_after_an_unconditional_one_of_equal_length():
    s = Schema.from_information_schema([
        ("dbo", "orders", "order_id", "int", 1), ("dbo", "orders", "customer_id", "int", 2), ("dbo", "orders", "payer_no", "int", 3),
        ("dbo", "customers", "customer_id", "int", 1), ("dbo", "customers", "payer_no", "int", 2)])
    p = plan(s)
    p.extended.append(ExtendedRelationship("orders", ["payer_no"], "customers", ["payer_no"], "SAP pack", note="x pack (m): only payer rows",
                                           kind="unique", where=[{"side": "target", "column": "payer_no", "in": [1]}]))
    out = paths.join_path(p, "orders", "customers")
    assert [bool(x.get("conditional")) for x in out["paths"]] == [False, True]
    assert out["paths"][0]["steps"][0]["on"] == ["customer_id = customer_id"]
    assert "choose" not in out                                  # the rule orders them, not the name


def test_the_builders_still_walk_key_joins_only(sap):
    assert paths.shortest_paths(sap, "sap_kna1", "sap_adrc") == []


# ------------------------------------------------------------------ 2. no fan-out where a held-back link is the one -

def test_a_partner_row_is_never_joined_to_every_order_of_its_customer(sap):
    """sap-15: the pack holds back VBPA.VBELN -> VBAK; the path through KNA1 on the customer number joins a partner row
    to every order of that customer. It is not offered; the held-back link leads with its caveat."""
    out = paths.join_path(sap, "sap_vbpa", "sap_vbak")
    assert all("sap_kna1" not in p["tables"] for p in out["paths"])
    first = out["paths"][0]
    assert first["held_back"] is True and first["tables"] == ["sap_vbpa", "sap_vbak"]
    assert first["steps"][0]["on"] == ["MANDT = MANDT", "VBELN = VBELN"]
    assert "only rows of sales documents" in first["steps"][0]["held_back"]
    assert out["not_offered"] == [{"tables": ["sap_vbpa", "sap_kna1", "sap_vbak"], "why": out["not_offered"][0]["why"]}]
    assert "not to one row of its own" in out["not_offered"][0]["why"]
    assert "no relationship in the plan joins a sap_vbpa row to its own sap_vbak row" in out["held_back"]
    assert "safest" not in out


def test_a_fan_out_path_says_so_and_comes_after_one_that_does_not():
    s = Schema.from_information_schema([
        ("dbo", "orders", "order_id", "int", 1), ("dbo", "orders", "customer_id", "int", 2), ("dbo", "orders", "region_id", "int", 3),
        ("dbo", "customers", "customer_id", "int", 1), ("dbo", "customers", "region_id", "int", 2),
        ("dbo", "visits", "visit_id", "int", 1), ("dbo", "visits", "customer_id", "int", 2), ("dbo", "visits", "region_id", "int", 3),
        ("dbo", "regions", "region_id", "int", 1)])
    out = paths.join_path(plan(s), "orders", "visits")
    assert out["paths"] and all(p["hops"] == 2 for p in out["paths"])
    flags = [bool(p.get("fan_out")) for p in out["paths"]]
    assert all(flags)                                           # both go up (customers, regions) and down again
    assert "goes up to customers and down again" in out["paths"][0]["fan_out"]
    assert paths.fan_out(["a", "b", "c"], [{"direction": "one-to-many"}, {"direction": "many-to-one"}]) == ""


# ------------------------------------------------------------------ 3. ties between roles ---------------------------

def test_equally_short_paths_with_different_meanings_say_choose_near_the_top(mill_plan):
    out = paths.join_path(mill_plan, "sales_orders", "customers")
    keys = list(out)
    assert keys.index("choose") < keys.index("paths")
    assert out["choose"]["paths"] == ["1: sales_orders.bill_to_customer_id = customers.customer_id",
                                      "2: sales_orders.ship_to_customer_id = customers.customer_id"]
    assert "role=" in out["choose"]["line"]


@pytest.mark.parametrize("start,end,role,column", [
    ("sales_orders", "customers", "ship-to", "ship_to_customer_id"),
    ("sales_orders", "customers", "bill-to", "bill_to_customer_id"),
    ("deliveries", "customers", "shipped to", "ship_to_customer_id"),
])
def test_role_words_pick_the_path_by_its_columns(mill_plan, start, end, role, column):
    out = paths.join_path(mill_plan, start, end, role=role)
    assert "choose" not in out and out["role"].startswith(repr(role))
    assert out["paths"][0]["steps"][-1]["on"][0].startswith(column)


def test_role_words_pick_the_path_by_its_middle_table(mill_plan):
    out = paths.join_path(mill_plan, "purchase_order_lines", "suppliers", role="ordered from")
    assert out["paths"][0]["tables"] == ["purchase_order_lines", "purchase_orders", "suppliers"]


def test_role_words_pick_the_sap_pack_role(sap):
    plain = paths.join_path(sap, "sap_vbrk", "sap_kna1")
    assert [x.split(" (")[-1] for x in plain["choose"]["paths"]] == ["sold_to)", "payer)"]
    out = paths.join_path(sap, "sap_vbrk", "sap_kna1", role="payer")
    assert out["paths"][0]["steps"][0]["on"] == ["MANDT = MANDT", "KUNRG = KUNNR"] and out["paths"][0]["steps"][0]["role"] == "payer"


def test_a_role_that_matches_nothing_leaves_the_choice_to_the_caller(mill_plan):
    out = paths.join_path(mill_plan, "sales_orders", "customers", role="warehouse")
    assert "choose" in out and "did not tell them apart" in out["choose"]["line"]


def test_one_path_needs_no_choice():
    out = paths.join_path(plan(seed.schema("shop")), "customers", "categories")
    assert "choose" not in out and "role" not in out


# ------------------------------------------------------------------ 4. answer size ----------------------------------

def test_the_tool_answer_refers_to_the_first_path_and_speaks_of_its_own_tables(mill_plan):
    full = paths.join_path(mill_plan, "sales_order_lines", "sales_orders")
    out = paths.join_path(mill_plan, "sales_order_lines", "sales_orders", compact=True)
    assert full["safest"]["tables"] == full["paths"][0]["tables"]
    assert out["safest"] == {"same_as": "paths[0]", "why": "the shortest path is also the safest"}
    cov = out["coverage"]
    assert cov["headline"].startswith("sales_order_lines: key ") and "sales_orders: key " in cov["headline"]
    assert list(cov["links"]) == ["rel:sales_order_lines.sales_order_id>sales_orders"]
    assert "tables" not in cov and "unlinked_first" not in cov          # not the whole plan's
    assert len(json.dumps(out, indent=2)) < len(json.dumps(full, indent=2))


def test_a_safest_path_that_differs_is_still_given_in_full():
    s = Schema.from_information_schema([
        ("dbo", "a", "a_id", "int", 1), ("dbo", "a", "b_id", "int", 2), ("dbo", "b", "b_id", "int", 1)])
    p = plan(s)
    out = paths.join_path(p, "a", "b", compact=True)
    assert out["safest"]["same_as"] == "paths[0]"
    paths._compact(out, p, None)                                         # idempotent
    assert out["safest"]["same_as"] == "paths[0]"


def test_with_coverage_keeps_the_pair_coverage():
    from fabric_backend import coverage
    p = plan(seed.schema("shop"))
    token = coverage.begin()
    try:
        coverage.note(p)
        text = json.dumps(paths.join_path(p, "orders", "customers", compact=True))
        assert json.loads(coverage.with_coverage(text, "join_path"))["coverage"] == json.loads(text)["coverage"]
    finally:
        coverage.end(token)


# ------------------------------------------------------------------ 5. plan summary size ----------------------------

def test_the_summary_carries_data_products_as_names_and_counts():
    brief = {"line": "Data products: x.", "rule_version": "v",
             "processes": [{"title": "Order to cash", "line": "long", "present": ["customer"], "partial": ["invoice"],
                            "missing": ["delivery", "payment"], "checked": [], "can_answer": ["q?"], "cannot_answer": ["r?"]}],
             "products": {"customer": {"state": "present"}}, "how": "rules",
             "tables": [{"table": "kunden", "product": "customer", "role": "master", "confidence": "high", "evidence": ["e"]}]}
    short = server._products_short(brief)
    assert short == {"line": "Data products: x.", "processes": {"Order to cash": "1 of 4 present, 1 partial; missing: delivery, payment"},
                     "tables": {"kunden": "customer"}, "more": short["more"]}
    assert "detail=\"full\"" in short["more"]
    assert server._products_short(None) is None


def test_a_cut_answer_keeps_as_many_items_as_fit():
    body = {"relationships": [f"table_{i:04d}.column -> other_{i:04d}" for i in range(1000)], "keys": {"a": "b"}}
    whole = len(json.dumps(body, indent=2))
    limit = int(whole * 0.7)
    text = compact.bounded(body, limit)
    out = json.loads(text)
    n = len(out["relationships"])
    assert len(text) <= limit and 500 < n < 1000                         # before JPATH1: halved to 500
    assert f"first {n} items" in out["truncated"]
    one_more = dict(body, relationships=body["relationships"][:n + 1], truncated=out["truncated"].replace(f"first {n} ", f"first {n + 1} "))
    assert len(json.dumps(one_more, indent=2)) > limit                   # one item more would not fit
