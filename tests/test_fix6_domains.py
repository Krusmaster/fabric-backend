"""Round FIX6 (29 December 2026), domain proposals: a domain is the same before and after its rows are counted, a table
between several others is placed by a stated rule or asked about, and a person's own cut is kept as given. Every table
and row is invented (Alpha AB)."""
import json

import pytest
import yaml

from fabric_backend import demo, domain_cut, domains, evidence, multi_system_demo, sap_demo, seed, server
from fabric_backend import mesh_pages as M
from fabric_backend.infer import PlanInputError, plan


def _sets():
    yield "shop", plan(seed.schema("shop"), keys=demo.DEMO_KEYS), demo.demo_validation()
    r = M.run()
    yield "alpha", r["plan"], r["counts"]
    for name, (s, ex) in {"sap": sap_demo.sqlite(), "sap full": sap_demo.sqlite(full=True), "several systems": multi_system_demo.sqlite()}.items():
        p = plan(s)
        yield name, p, evidence.validate(p, ex, max_items=200)


def _t(name, *key):
    return {"name": name, "key": list(key)}


def _r(source, cols, target, tcols=None, **more):
    cols = cols.split("+")
    return {"source": source, "source_cols": cols, "target": target, "target_cols": tcols.split("+") if tcols else cols, "rule": "R1", **more}


def _reason(d, table):
    return next(x["reasons"][table] for x in d["domains"] if table in x["reasons"])


# ------------------------------------------------------------------ the same before and after the count

def test_names_tables_and_contract_ids_are_the_same_before_and_after_the_rows_are_counted():
    for name, p, counts in _sets():
        a, b = domains.draft(p, "s", "lh"), domains.draft(p, "s", "lh", counts)
        assert [(d["name"], d["slug"], d["tables"], d["name_reason"]) for d in a["domains"]] == \
            [(d["name"], d["slug"], d["tables"], d["name_reason"]) for d in b["domains"]], name
        ids = [{k: (yaml.safe_load(c)["id"], yaml.safe_load(c)["dataProduct"]) for k, c in d["contracts"].items()} for d in (a, b)]
        assert ids[0] == ids[1] and ids[0], name
        assert a["unassigned"] == b["unassigned"] and a.get("questions") == b.get("questions"), name


def test_the_counts_are_still_shown_beside_each_link_between_domains():
    r = M.run()
    assert all("check" not in i for i in r["confirmed"]["interfaces"])
    assert r["checked"]["interfaces"] and all(i["check"] for i in r["checked"]["interfaces"])


def test_customers_are_not_part_of_finance_because_both_refer_to_the_company_code():
    p = plan(sap_demo.sqlite(full=True)[0])
    names = {d["name"]: set(d["tables"]) for d in domains.propose_plan(p)["domains"]}       # no row is read
    assert tuple(names) == sap_demo.EXPECTED_FULL["products"]
    assert {"sap_kna1", "sap_knb1", "sap_adrc"} <= names["customer master"] and "sap_acdoca" in names["finance"]


# ------------------------------------------------------------------ a table between several others

def test_a_table_goes_with_the_one_that_leads_to_the_others():
    tables = [_t("heads", "h"), _t("lines", "h", "n"), _t("splits", "h", "n", "k"), _t("alpha", "a")]
    d = domains.propose(tables, [_r("lines", "h", "heads"), _r("splits", "h", "heads"), _r("splits", "h+n", "lines"), _r("heads", "a", "alpha")])
    assert _reason(d, "splits").startswith("part of lines's aggregate") and "lines leads to heads itself" in _reason(d, "splits")


def test_a_table_goes_with_the_one_of_its_own_public_sap_area():
    tables = [_t("sap_KNB1", "KUNNR", "BUKRS"), _t("sap_KNA1", "KUNNR"), _t("sap_T001", "BUKRS")]
    d = domains.propose(tables, [_r("sap_KNB1", "BUKRS", "sap_T001"), _r("sap_KNB1", "KUNNR", "sap_KNA1")])
    assert "part of sap_KNA1's aggregate" in _reason(d, "sap_KNB1") and "both are customer master tables" in _reason(d, "sap_KNB1")


def test_a_table_goes_with_the_only_one_it_is_named_after():
    tables = [_t("order_details", "order_id", "product_id"), _t("orders", "order_id"), _t("products", "product_id")]
    d = domains.propose(tables, [_r("order_details", "product_id", "products"), _r("order_details", "order_id", "orders")])
    assert "part of orders's aggregate" in _reason(d, "order_details") and "named after orders alone" in _reason(d, "order_details")


def _two_groups():
    tables = [_t("bins", "bin_id"), _t("racks", "rack_id"), _t("zones", "zone_id"), _t("items", "item_id"), _t("brands", "brand_id"),
              _t("makes", "make_id"), _t("levels", "bin_id", "item_id"), _t("level_notes", "bin_id", "item_id", "n")]
    rels = [_r("bins", "rack_id", "racks"), _r("bins", "zone_id", "zones"), _r("racks", "zone_id", "zones"),
            _r("items", "brand_id", "brands"), _r("items", "make_id", "makes"), _r("brands", "make_id", "makes"),
            _r("levels", "bin_id", "bins"), _r("levels", "item_id", "items"), _r("level_notes", "bin_id+item_id", "levels")]
    return tables, rels


def test_between_two_domains_the_answer_asks_and_places_nothing():
    tables, rels = _two_groups()
    for order in (rels, rels[::-1]):                                   # nor does the order of the links decide
        d = domains.propose(tables, order)
        assert sorted(x["tables"] for x in d["domains"]) == [["bins", "racks", "zones"], ["brands", "items", "makes"]]
        (q,) = d["questions"]
        assert q["table"] == "levels" and q["with_it"] == ["level_notes"] and {o["table"]: o["domain"] for o in q["options"]} == {
            "bins": next(x["name"] for x in d["domains"] if "bins" in x["tables"]), "items": next(x["name"] for x in d["domains"] if "items" in x["tables"])}
        assert "bins or items" in q["question"] and "`domains`" in q["answer"]
        why = {u["table"]: u["reason"] for u in d["unassigned"]}
        assert set(why) == {"levels", "level_notes"} and "no rule says which it belongs with" in why["levels"]


def test_renaming_the_two_does_not_move_the_table_between_them():
    tables, rels = _two_groups()
    swap = {"bins": "z_bins", "items": "a_items"}
    tables = [{**t, "name": swap.get(t["name"], t["name"])} for t in tables]
    rels = [{**r, "source": swap.get(r["source"], r["source"]), "target": swap.get(r["target"], r["target"])} for r in rels]
    d = domains.propose(tables, rels)
    assert [q["table"] for q in d["questions"]] == ["levels"] and not any("levels" in x["tables"] for x in d["domains"])


# ------------------------------------------------------------------ a person's own cut

CUT = {"Sales & orders": ["orders", "ORDER_LINES", "customers", "nothing_here"], "Stock": ["stock_levels", "warehouses", "orders", "stock_levels"],
       "Catalogue": ["products"], "Later": []}


def test_a_persons_cut_is_kept_as_given_and_says_what_it_leaves_open():
    r = M.run()
    d = domains.draft(r["plan"], "alpha", "alpha_lh", r["counts"], cut=CUT)
    assert [(x["name"], x["tables"]) for x in d["domains"]] == [
        ("Sales & orders", ["orders", "order_lines", "customers"]), ("Stock", ["stock_levels", "warehouses", "orders"]),
        ("Catalogue", ["products"]), ("Later", [])]
    c = d["cut"]
    assert c["not_in_the_plan"] == [{"domain": "Sales & orders", "table": "nothing_here"}] and c["no_tables"] == ["Later"]
    assert c["not_in_a_domain"] == ["invoice_lines", "invoices", "payments", "returns", "shipment_lines", "shipments", "status_log"]
    assert c["named_twice"] == [{"table": "orders", "domains": ["Sales & orders", "Stock"], "times": 2},
                                {"table": "stock_levels", "domains": ["Stock"], "times": 2}]
    assert c["crossing"] == {"links": 2, "pairs": [
        {"consumer": "sales_orders", "provider": "catalogue", "links": 1, "links_counted": 1, "rows_that_find_nothing": 0},
        {"consumer": "stock", "provider": "catalogue", "links": 1, "links_counted": 1, "rows_that_find_nothing": 2}]}
    assert set(d["contracts"]) == {"sales_orders", "stock", "catalogue"} and "questions" not in d
    assert yaml.safe_load(d["contracts"]["stock"])["name"] == "Stock"


def test_without_counts_the_cut_gives_no_number_of_rows():
    c = domain_cut.read(M.run()["plan"], CUT)["cut"]
    assert all("rows_that_find_nothing" not in x for x in c["crossing"]["pairs"]) and "not counted in the rows" in c["line"]


@pytest.mark.parametrize("bad", [{}, [], {"": ["orders"]}, {"a" * 81: ["orders"]}, {"sales": "orders"}, {"sales": [1]}, {"a\nb": []},
                                 {f"d{i}": [] for i in range(61)}])
def test_a_cut_that_cannot_be_read_is_an_error_in_words(bad):
    with pytest.raises(PlanInputError, match="^domains: "):
        domain_cut.given(bad)


def test_the_tool_takes_the_cut(monkeypatch):
    monkeypatch.setattr(server, "_plan", lambda *a, **k: (M.run()["plan"], None, None))
    ask = lambda **k: json.loads(server.domain_draft("Alpha", "alpha_lh", "alpha", **k))
    own, proposed = ask(domains=CUT), ask()
    assert [x["name"] for x in own["domains"]] == list(CUT) and own["note"].startswith("Your own domains, kept as you gave them")
    assert "cut" not in proposed and proposed["note"].startswith("A proposal from keys and relationships")
    assert "Krusgraph creates no Fabric domain" in own["note"] and ask(domains={})["error"].startswith("domains: ")


def test_a_suggested_product_is_in_the_persons_domain(monkeypatch):
    monkeypatch.setenv("KRUSGRAPH_PRODUCT_SUGGESTIONS", "1")
    from fabric_backend import product_suggestions as S
    p = plan(sap_demo.sqlite()[0])
    names = [t.name for t in p.schema]
    d = domains.draft(p, "sap", "demo", cut={"Alpha": names})
    got = S.draft_part(p, "sap", "demo", None, 0, 10**6, d["domains"])["product_contracts"]
    assert got and {yaml.safe_load(c)["domain"] for c in got.values()} == {"Alpha"}
