"""XL1 (27 December 2026): the same product and the same supplier across systems, by cross_match's rules and counts,
behind KRUSGRAPH_CONCEPT_MASTERS (fabric_backend/concept_masters.py; docs/MULTI-SYSTEM-DEMO.md, round XL1).

What must hold:
- the GS1 check digit, right and wrong, for GTIN-8, -12, -13 and -14, the same in Python and in the SQL the count sends;
- with the switch off: no product or supplier master, nothing counted, and the customer's answers as before;
- products by GTIN and suppliers by VAT id on the demo's supply extension (multi_system_demo.SUPPLY), against its
  known answer: every pair Accept joins is the same real product or supplier; a GTIN with a wrong check digit never
  pairs and is a finding; the number-series trap and the look-alike name are never accepted; duplicates are a
  warning and never joined;
- the shared Product and Supplier (gold and ontology) exist only once a match of that concept is accepted.

Synthetic rows only; nothing is sent to Fabric.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from types import SimpleNamespace

import pytest

from fabric_backend import concept_masters as CM
from fabric_backend import cross_match as X
from fabric_backend import multi_system_demo as demo
from fabric_backend import ontology as O

FLAG = CM.FLAG
GTIN = "match:sap.MARA.EAN11>bc.ITEM.GTIN"
VAT = "match:m3.CIDMAS.VRNO>sap.LFA1.STCEG"
SERIES = "match:bc.VENDOR.OUR_ACCOUNT_NO>m3.CIDMAS.SUNO"
NAME = "match:m3.CIDMAS.SUNM~sap.LFA1.NAME1"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


@pytest.fixture
def supply():
    return demo.sqlite(data=demo.tables(schemas=demo.SUPPLY))


def _lite(sql: str) -> str:
    sql = sql.replace("CREATE OR REPLACE TABLE", "CREATE TABLE").replace(" AS STRING)", " AS TEXT)")
    return sql.replace("REGEXP_REPLACE(", "LTRIM(").replace(", '^0+', '')", ", '0')")


def _entities() -> dict[tuple, str]:
    """{(schema, key text): the real product or supplier} from the demo's world, never written."""
    t, w = demo.tables(schemas=demo.SUPPLY), demo.world(schemas=demo.SUPPLY)
    keys = {("m3", "CIDMAS"): (0, 1), ("sap", "LFA1"): (0, 1), ("bc", "VENDOR"): (0,), ("sap", "MARA"): (0, 1),
            ("bc", "ITEM"): (0,)}
    out = {}
    for (sch, tbl), idx in keys.items():
        for row, e in zip(t[sch][tbl][2], w[sch][tbl]):
            out[(sch, "|".join(str(row[i]) for i in idx))] = e
    return out


def _counted(supply):
    s, ex = supply
    return s, ex, CM.count(s, ex)


def _by_id(res: dict) -> dict:
    return {c["id"]: c for r in res.values() for c in r["candidates"]}


# ------------------------------------------------------------------------------------------------ the check digit
@pytest.mark.parametrize("value", ["96385074", "036000291452", "4006381333931", "10012345678902", "00012345600012",
                                   "400-638133393-1", " 4006381333931 "])
def test_a_gtin_with_its_check_digit_is_valid(value):
    assert CM.gtin_valid(value)


@pytest.mark.parametrize("value", ["96385075", "036000291453", "4006381333932", "10012345678903", "400638133393",
                                   "4006381333931X", "123456789", "40063813339311234", "", None])
def test_a_wrong_check_digit_or_length_is_not(value):
    assert not CM.gtin_valid(value)


def test_the_check_digit_by_gs1_weights():
    assert [CM.gtin_check_digit(b) for b in ("9638507", "03600029145", "400638133393", "1001234567890")] == [4, 2, 1, 2]


def test_the_sql_steps_give_what_python_gives():
    values = ["96385074", "96385075", "036000291452", "036000291453", "4006381333931", "4006381333932",
              "10012345678902", "10012345678903", "400-6381333931", "4006 381333931", "123456789", "ABCDEFGH", "", None]
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE t (i INTEGER, v TEXT)")
    con.executemany("INSERT INTO t VALUES (?, ?)", list(enumerate(values)))
    from fabric_backend.dialects import TSQL, sqlite_sql
    sql = "SELECT i, v AS v FROM t"
    for f in CM.gtin_steps(TSQL):
        sql = f"SELECT x.i, {f('x.v')} AS v FROM ({sql}) AS x"
    got = dict(con.execute(sqlite_sql(sql)).fetchall())
    assert [got[i] for i in range(len(values))] == [CM.gtin_normal(v) for v in values]
    assert got[0] == "00000096385074" and got[1] == "#00000096385075" and got[8] == "04006381333931"


def test_only_gtin_columns_are_product_identifiers(on):
    ident = CM.identifier_for("product")
    assert [ident(c) for c in ("GTIN", "EAN11", "UniversalProductCode", "EAN", "ProductCode", "MATNR")] == \
        ["GTIN", "GTIN", "GTIN", "GTIN", None, None]
    sup = CM.identifier_for("supplier")
    assert [sup(c) for c in ("VAT_REGISTRATION_NO", "STCEG", "VRNO", "NAME")] == ["vat id", "vat id", "vat id", None]
    assert X.identifier_of("VAT_REGISTRATION_NO") is None             # the customer's word list is as it was


# ------------------------------------------------------------------------------------------------ the switch
def test_off_no_product_or_supplier_master_and_nothing_counted(monkeypatch, supply):
    monkeypatch.delenv(FLAG, raising=False)
    s, ex = supply
    assert CM.masters("product") == () and CM.masters("supplier") == ()
    assert X.sides(s, "product") == {} and X.sides(s, "supplier") == {} and CM.count(s, ex) == {}


def test_the_customer_answer_is_the_same_with_the_switch_on_or_off(monkeypatch, supply):
    s, ex = supply
    monkeypatch.delenv(FLAG, raising=False)
    off = X.count(s, ex)
    monkeypatch.setenv(FLAG, "1")
    assert X.count(s, ex) == off and not any(c.get("concept") for c in off["candidates"])


def test_the_four_schemas_are_unchanged_by_the_extension():
    t = demo.tables(schemas=demo.SUPPLY)
    four = demo.tables()
    assert list(t) == [*demo.SCHEMAS, "sap", "bc"]
    assert {k: t[k] for k in demo.SCHEMAS if k != "m3"} == {k: v for k, v in four.items() if k != "m3"}
    assert {k: v for k, v in t["m3"].items() if k != "CIDMAS"} == four["m3"]
    assert demo.notebook_cells() == demo.notebook_cells(schemas=demo.SCHEMAS)


def test_the_supply_notebook_writes_what_the_tables_hold():
    cells = demo.notebook_cells(schemas=demo.SUPPLY)
    assert cells[2][1].endswith(demo.SUPPLY_GENERATOR) and "DRY_RUN = True" in cells[1][1]
    ns: dict = {}
    exec(cells[2][1], ns)
    data, sup = ns["generate"](demo.SEED)[0], ns["generate_supply"](demo.SEED)[0]
    data = {**data, "m3": {**data["m3"], **sup["m3"]}, "sap": sup["sap"], "bc": sup["bc"]}
    assert data == demo.tables(schemas=demo.SUPPLY) and "generate_supply(SEED)" in cells[3][1]


def test_the_masters_carry_the_packs_names(on):
    tables = {(m["system"], m["table"]): m["key"] for c in CM.CONCEPTS for m in CM.BUILT_IN[c]}
    assert tables[("SAP", "MARA")] == ("MANDT", "MATNR") and tables[("SAP", "LFA1")] == ("MANDT", "LIFNR")
    assert tables[("Business Central", "ITEM")] == ("NO",) and tables[("Business Central", "VENDOR")] == ("NO",)
    cards = {m["table"]: m for m in CM.masters("product") if m.get("card")}
    assert set(cards) == {"articles", "products", "InventTable"} and cards["products"]["number_is_row_id"]
    assert not [m for m in CM.masters("supplier") if m.get("card")]     # no card names a supplier object


# ------------------------------------------------------------------------------------------------ products
def test_products_match_by_gtin_and_a_wrong_check_digit_is_a_finding(on, supply):
    s, ex, res = _counted(supply)
    assert set(res) == {"product", "supplier"}
    c = _by_id(res)[GTIN]
    k = c["counts"]
    assert c["concept"] == "product" and c["norm"] == "GTIN" and c["identifier"] == "GTIN"
    assert k["offer"] == "accept" and k["a_bad"] == 0 and k["b_bad"] == 1
    assert "1 bc.ITEM value fails the GS1 check digit: a finding, never a match" in k["warnings"]
    assert "1 bc.ITEM row shares an identifier with more than one sap.MARA row: never joined" in k["warnings"]
    assert X.line(c) == ("40 of 41 SAP products found in Business Central (98 %), by GTIN. "
                         "Accept is offered.")
    truth = _entities()
    sd = X.sides(s, "product")
    pairs = ex(X.pairs_sql(c, sd, joined_only=True))
    assert len(pairs) == k["would_join"] == 38
    for r in pairs:                                      # every pair Accept joins is the same product, by every length
        assert truth[("sap", f"{r['a0']}|{r['a1']}")] == truth[("bc", r["b0"])]
    joined = {truth[("bc", r["b0"])] for r in pairs}
    assert "P8" not in joined and "P12" not in joined and "P50" not in joined   # bad digit, duplicate, only in BC


# ------------------------------------------------------------------------------------------------ suppliers
def test_suppliers_by_vat_id_hold_the_known_answer(on, supply):
    s, ex, res = _counted(supply)
    c = _by_id(res)[VAT]
    assert c["concept"] == "supplier" and c["counts"]["offer"] == "accept"
    truth = _entities()
    for r in ex(X.pairs_sql(c, X.sides(s, "supplier"), joined_only=True)):
        assert truth[("m3", f"{r['a0']}|{r['a1']}")] == truth[("sap", f"{r['b0']}|{r['b1']}")]
    assert X.summary(res["supplier"])["line"] == "3 systems with suppliers. 3 links to accept, 2 findings, 3 for review."


def test_the_same_number_series_is_a_finding_and_is_never_accepted(on, supply):
    s, ex, res = _counted(supply)
    c = _by_id(res)[SERIES]
    assert c["rule"] == "M2" and c["counts"]["offer"] == "finding" and 0 < c["counts"]["share"] < X.HOLDS
    truth = _entities()
    pairs = ex(X.pairs_sql(c, X.sides(s, "supplier")))
    assert pairs and all(truth[("bc", r["a0"])] != truth[("m3", f"{r['b0']}|{r['b1']}")]
                         for r in pairs)                 # every coincidence is two different companies
    items = X.merge([X.card(c)], None)
    with pytest.raises(X.MatchDecisionError, match="fewer than 95 %"):
        X.decide(items, [{"item": SERIES, "review": "accepted"}])


def test_a_look_alike_name_is_for_review_only(on, supply):
    _s, _ex, res = _counted(supply)
    c = _by_id(res)[NAME]
    assert c["rule"] == "M5" and c["counts"]["offer"] == "review"
    with pytest.raises(X.MatchDecisionError, match="review only"):
        X.decide(X.merge([X.card(c)], None), [{"item": NAME, "review": "accepted"}])


def test_duplicates_are_a_warning_and_never_joined(on, supply):
    s, ex, res = _counted(supply)
    c = _by_id(res)[VAT]
    assert c["counts"]["b_multi"] == 1 and any("never joined" in w for w in c["counts"]["warnings"])
    acc = X.decide(X.merge([X.card(c)], None), [{"item": VAT}])
    assert X.never_joined(X.accepted(acc, "supplier")) == ["1 SAP supplier matches more than one Infor M3 supplier: never joined."]
    truth = _entities()
    joined = {truth[("sap", f"{r['b0']}|{r['b1']}")] for r in ex(X.pairs_sql(c, X.sides(s, "supplier"), joined_only=True))}
    assert "S3" not in joined


# ------------------------------------------------------------------------------------------------ the shared entity
def _decided(supply, ids=None):
    s, ex, res = _counted(supply)
    items = X.merge(CM.cards(res), None)
    want = ids if ids is not None else [m["id"] for m in items if m["offer"] == "accept"]
    return s, ex, X.decide(items, [{"item": i} for i in want])


def test_nothing_shared_until_a_match_is_accepted(on, supply):
    s, _ex, items = _decided(supply, [])
    assert CM.shared(items) == [] and CM.build_specs(items, s) == []
    assert X.accepted(items) == [] and X.shared_entity(items) is None   # products and suppliers are never customers
    assert {c: d["shared"] for c, d in CM.dry_runs(items, s).items()} == {"product": None, "supplier": None}


def test_the_shared_supplier_gold_holds_one_key_per_company(on, supply):
    s, ex, items = _decided(supply)
    specs = {sp["concept"]: sp for sp in CM.build_specs(items, s)}
    assert list(specs) == ["product", "supplier"] and specs["supplier"]["tables"] == ["xref_supplier", "dim_supplier"]
    con = ex.connection
    con.execute("ATTACH DATABASE ':memory:' AS gold")
    for sp in specs.values():
        for _n, sql in sp["statements"]:
            con.execute(_lite(sql))
        assert all(con.execute(_lite(q)).fetchone()[0] == 0 for _label, q in sp["checks"])
    truth = _entities()
    keys = defaultdict(set)
    for system, key, k in con.execute("SELECT source_system, source_key, supplier_key FROM gold.xref_supplier"):
        keys[k].add(truth[(system, key)])
    assert all(len(v) == 1 for v in keys.values())       # no key holds two companies
    assert con.execute("SELECT COUNT(*) FROM gold.dim_supplier").fetchone()[0] == len(keys) == 24
    pk = defaultdict(set)
    for system, key, k in con.execute("SELECT source_system, source_key, product_key FROM gold.xref_product"):
        pk[k].add(truth[(system, key)])
    assert all(len(v) == 1 for v in pk.values())


def test_the_ontology_gets_supplier_and_product_only_when_accepted(on, supply):
    from fabric_backend.infer import plan as infer_plan
    s, _ex, items = _decided(supply, [VAT])
    specs = CM.build_specs(items, s)
    assert [sp["concept"] for sp in specs] == ["supplier"]
    p = infer_plan(s)
    plan, bound = O.with_concepts(p, specs)
    assert list(bound) == ["Supplier"] and bound["Supplier"][:2] == ("gold", "dim_supplier")
    assert plan.keys["Supplier"] == (["supplier_key"], "XL1")
    assert O.with_concepts(p, [])[1] == {}
    _s, _e, both = _decided(supply)
    assert [b for b in O.with_concepts(p, CM.build_specs(both, s))[1]] == ["Product", "Supplier"]


# ------------------------------------------------------------------------------------------------ the workload
def test_check_adds_the_concept_cards_only_with_the_switch(monkeypatch, supply):
    from fabric_backend import workload_api as W
    s, ex = supply
    p = SimpleNamespace(schema=s)
    monkeypatch.delenv(FLAG, raising=False)
    off = W.count_matches(p, ex, 200)
    assert "concepts" not in off and not any(c.get("concept") for c in off["cards"])
    monkeypatch.setenv(FLAG, "1")
    got = W.count_matches(p, ex, 200)
    assert got["cards"][:len(off["cards"])] == off["cards"] and got["summary"] == off["summary"]
    assert set(got["concepts"]) == {"product", "supplier"} and got["queries"] == off["queries"] + 9
    rv = {"source": {"schema": "+".join(demo.SUPPLY)}}
    W.with_matches(rv, None, [{"item": VAT}], fresh=got)
    assert "shared" not in rv and [c["entity"] for c in rv["shared_concepts"]] == ["Supplier"]
    carried = W.shared_customer_of(rv, {"gold_views": {}}, {})
    assert carried["matches"] == [] and [m["id"] for m in carried["concept_matches"]] == [VAT]
    assert W.match_view(rv)["shared_concepts"] == rv["shared_concepts"]


def test_the_gold_notebook_builds_the_shared_supplier(on, supply):
    from fabric_backend import gold as G
    s, _ex, items = _decided(supply, [VAT])
    sp = CM.build_specs(items, s)[0]
    cells = G.concept_cells({"gold_schema": "gold"}, sp)
    assert cells[0][1].startswith("## The supplier shared across Infor M3 and SAP")
    assert "The shared supplier breaks" in cells[1][1] and "xref_supplier" in cells[1][1]


def test_create_binds_supplier_beside_customer_from_what_the_build_handed_over(on, supply):
    from fabric_backend import server as S
    from fabric_backend.infer import plan as infer_plan
    s, ex = supply
    cust = [X.card(c) for c in X.count(s, ex)["candidates"]]
    items = X.merge(cust + CM.cards(CM.count(s, ex)), None)
    items = X.decide(items, [{"item": VAT}, {"item": "match:d365.account.accountnumber>m3.OCUSMA.CUNO"}])
    p = infer_plan(s)
    tok = S.SHARED_CUSTOMER.set({"matches": X.accepted(items), "concept_matches": X.accepted(items, "supplier"),
                                 "gold_schema": "gold"})
    try:
        specs = S.shared_concepts_spec(p)
        parts = O.ontology_parts(p, "onto", workspace_id="w", item_id="i", item_name="lh",
                                 shared=S._ontology_shared(S.shared_customer_spec(p), specs))
        gold = S._with_shared({"gold_schema": "gold"}, p)
    finally:
        S.SHARED_CUSTOMER.reset(tok)
    assert [sp["concept"] for sp in specs] == ["supplier"]
    assert "entityName: dim_customer" in parts["tables/Customer.tmdl"]
    assert "entityName: dim_supplier" in parts["tables/Supplier.tmdl"] and "tables/Product.tmdl" not in parts
    assert gold["shared_customer"]["tables"][:2] == ["xref_customer", "dim_customer"]
    assert [c["tables"] for c in gold["shared_concepts"]] == [["xref_supplier", "dim_supplier"]]


def test_off_the_build_hands_over_no_concept(monkeypatch, supply):
    from fabric_backend import server as S
    from fabric_backend import workload_api as W
    from fabric_backend.infer import plan as infer_plan
    monkeypatch.setenv(FLAG, "1")
    s, ex = supply
    items = X.decide(X.merge(CM.cards(CM.count(s, ex)), None), [{"item": VAT}])
    monkeypatch.delenv(FLAG)
    rv = {"matches": items}
    assert W.shared_customer_of(rv, {"gold_views": {}}, {}) is None   # nothing customer accepted, switch off: as before
    tok = S.SHARED_CUSTOMER.set({"matches": [], "concept_matches": X.accepted(items, "supplier"), "gold_schema": "gold"})
    try:
        assert S.shared_concepts_spec(infer_plan(s)) is None
    finally:
        S.SHARED_CUSTOMER.reset(tok)
