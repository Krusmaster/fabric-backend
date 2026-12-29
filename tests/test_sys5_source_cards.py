"""SYS5: source cards and small knowledge packs for Odoo, Stripe, Adyen, WooCommerce and Dolibarr, behind
KRUSGRAPH_SOURCE_CARDS3 (docs/SOURCE-CARDS-3.md). Invented rows (card3_demos), no network."""
from __future__ import annotations

import json
import re

import pytest

from fabric_backend import card3_demos as demo, card_masters, concept_masters, cross_match, document_links, evidence, graphs, \
    ingest_plan as ip, packs_together, sap_pack, semantic_model as sm, source_cards3 as S
from fabric_backend.infer import plan as infer_plan

NEW = ("adyen", "dolibarr", "odoo", "stripe", "woocommerce")
INFO = {"item_kind": "Lakehouse", "item_name": "invented"}


@pytest.fixture
def env(monkeypatch):
    flags = (S.FLAG, card_masters.FLAG, concept_masters.FLAG)

    def set_(*on):
        for f in flags:
            monkeypatch.delenv(f, raising=False)
        for f in on:
            monkeypatch.setenv(f, "1")
    set_()
    return set_


def _raw() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(S.DIR.glob("*.json"))}


# ------------------------------------------------------------------------------------------------ the switch off
def test_off_nothing_is_read_and_every_hook_gives_back_what_it_got(env):
    assert not S.on() and S.cards() == {} and S.packs() == {}
    assert not set(NEW) & set(ip.cards()) and ip.detect("Revenue from Odoo, Stripe, Adyen, WooCommerce and Dolibarr") == []
    assert not set(S.PACK_NAMES) & set(sap_pack.available()) and not set(S.PACK_NAMES) & set(packs_together.gated_packs())
    base, fields, docs, rows = {"vat id": ("vat",)}, ({"system": "x"},), ({"table": "y"},), [{"table": "account_move", "column": "amount_total"}]
    assert S.identifiers(base) is base and S.reference_fields(fields) is fields and S.extend_documents(docs) is docs
    assert S.card_measures(None, [], rows, None) is rows and S.link_shapes(None) == {}
    roles = {"account_move": {"role": "other"}}
    assert S.pack_roles(None, roles, {}) is roles


@pytest.mark.parametrize("schema", demo.SCHEMAS)
def test_off_the_five_systems_are_read_by_the_general_rules_only(env, schema):
    s, _ = demo.sqlite(schema)
    p = infer_plan(s)
    assert getattr(p, "pack", None) is None
    assert not any("smallest unit" in m["why"] or "credit note" in m["why"] for m in sm.draft(p, INFO)["summary"]["measures"])


def test_off_no_payment_document_and_no_new_reference(env):
    s, _ = demo.sqlite()
    assert not any(d["kind"] == "payment" or d["system"] in NEW for ds in document_links.documents(s).values() for d in ds)
    assert document_links.candidates(s) == []


# ------------------------------------------------------------------------------------------------ the cards
def test_each_card_loads_and_is_sound(env):
    old = set(ip.cards())
    env(S.FLAG)
    cs = ip.cards()
    assert set(cs) == old | set(NEW) and ip.problems() == []
    for cid in NEW:
        c = cs[cid]
        assert c["card_path"] == f"sources/cards3/{cid}.json" and c["written"].startswith("2026-12-28, round SYS5")
        assert c["traps"] and c["limits"] and c["questions"]
        for f in c["facts"].values():
            assert f["url"].startswith("https://") and f["read_on"] == ("2026-12-29" if re.match(r"https://docs\.(stripe|adyen)\.com/", f["url"]) else "2026-12-28")
            assert (f["read"] == "learn") == ("learn.microsoft.com" in f["url"]) == bool(f.get("page_updated"))
            assert f["unverified"] is (f["read"] == "third_party_file")


@pytest.mark.parametrize("cid", NEW)
def test_every_column_a_card_names_is_in_its_facts(cid):
    c = _raw()[cid]
    says = " ".join(f["says"] for f in c["facts"].values())
    named = {x for o in c["objects"] for k in ("key", "change_columns", "require_columns", "gtin_columns") for x in o.get(k, [])}
    named |= {o["number"] for o in c["objects"] if o.get("number")}
    m = c.get("match") or {}
    named |= {x for k in ("key", "identifier_columns", "domain_columns", "require_columns") for x in m.get(k, [])} | {m.get("number"), m.get("name_column")} - {None}
    for name in named - {None}:
        assert re.search(rf"(?<![A-Za-z_]){re.escape(name)}(?![A-Za-z_])", says), (cid, name)
    for link in c["links"]:
        assert {link["from"], link["to"]} <= {o["id"] for o in c["objects"]}


@pytest.mark.parametrize("name,route,rule", [("Odoo", "copy_job", "I5"), ("WooCommerce", "copy_job", "I5"), ("Dolibarr", "copy_job", "I5"),
                                             ("Stripe", "notebook_draft", "I7"), ("Adyen", "notebook_draft", "I7")])
def test_the_way_into_fabric(env, name, route, rule):
    env(S.FLAG)
    s = ip.build(f"Revenue per customer from {name}")["systems"][0]
    assert (s["route"]["route"], s["route"]["rule"]) == (route, rule)


# ------------------------------------------------------------------------------------------------ the packs on the rows
@pytest.mark.parametrize("schema,pack,links", [("odoo", "odoo", 25), ("stripe", "stripe", 11), ("woo", "woocommerce", 9), ("dolibarr", "dolibarr", 9)])
def test_the_pack_gives_keys_and_links_that_hold(env, schema, pack, links):
    env(S.FLAG)
    s, execute = demo.sqlite(schema)
    p = infer_plan(s)
    v = evidence.validate(p, execute)
    assert p.pack["pack"] == pack and len(v["relationships"]) == links
    assert all(k["verdict"].startswith("unique in all") for k in v["keys"]) and not any(r["orphans"] for r in v["relationships"])


def test_the_general_name_rules_find_no_link_in_any_of_them(env):
    """Why the packs exist: every key is called id or rowid, and the links say `customer` or `fk_soc`."""
    for schema in demo.SCHEMAS:
        assert not infer_plan(demo.sqlite(schema)[0]).relationships, schema


def test_a_zero_is_no_reference_only_where_the_pack_says_so(env):
    env(S.FLAG)
    s, execute = demo.sqlite("woo")
    links = {(r["source"], r["columns"][0]): r for r in evidence.validate(infer_plan(s), execute)["relationships"]}
    assert links["wp_wc_orders", "parent_order_id"]["rows_with_value"] == 1                      # the refund only, not fifteen zeros
    assert links["wp_wc_orders", "customer_id"]["target_columns"] == ["user_id"]


def test_woocommerces_customer_id_joined_by_name_finds_another_person():
    t = demo.woo()
    orders, people = t["wp_wc_orders"][2], t["wp_wc_customer_lookup"][2]
    by_customer, by_user = {r[0]: r for r in people}, {r[1]: r for r in people}
    first = next(o for o in orders if o[6] == 101)
    assert by_customer[101][4] == "shop@shop.example" and by_user[101][4] == first[7]


def test_the_lines_follow_their_document_and_not_a_shared_customer(env):
    env(S.FLAG)
    s, execute = demo.sqlite("odoo")
    p = infer_plan(s)
    a = graphs.analyze(p, evidence.validate(p, execute))
    active = {(e["source"], e["target"]) for e in a["active_relationships"]}
    assert {("account_move_line", "account_move"), ("sale_order_line", "sale_order"), ("sale_order", "res_partner"), ("account_move", "res_partner")} <= active
    assert ("account_move_line", "res_partner") not in active
    assert {t: a["roles"][t]["role"] for t in ("account_move", "account_move_line", "sale_order", "res_partner", "product_product")} == {
        "account_move": "fact", "account_move_line": "fact", "sale_order": "fact", "res_partner": "dimension", "product_product": "dimension"}


# ------------------------------------------------------------------------------------------------ across the systems
def test_a_payment_is_tied_to_the_sale_by_reference(env):
    env(S.FLAG)
    s, execute = demo.sqlite()
    r = document_links.count(s, execute)
    offers = {c["id"]: document_links.card(c)["offer"] for c in r["candidates"]}
    assert {k for k, v in offers.items() if v == "accept"} == {
        "dlink:odoo.payment_transaction.provider_reference>stripe.payment_intents.id",
        "dlink:woo.wp_wc_orders.transaction_id>adyen.notification_items.pspReference",
        "dlink:adyen.notification_items.merchantReference>woo.wp_wc_orders.id"}
    assert set(offers.values()) == {"accept", "finding"}                                         # tried against the others, found nowhere


def test_customers_and_products_across_the_systems(env):
    env(S.FLAG, card_masters.FLAG, concept_masters.FLAG)
    s, execute = demo.sqlite()
    c = {x["id"]: x for x in cross_match.count(s, execute)["candidates"]}
    vat = c["match:odoo.res_partner.vat>dolibarr.llx_societe.tva_intra"]
    assert vat["rule"] == "M1" and cross_match.card(vat)["offer"] == "finding"                   # planted: one customer has "/" for its VAT number
    assert not any(k.startswith("match:woo") and x["rule"] in ("M5", "M6") for k, x in c.items())   # a shop's customers are people
    p = {x["id"]: cross_match.card(x)["offer"] for x in cross_match.count(s, execute, concept="product")["candidates"]}
    assert p["match:odoo.product_product.barcode>dolibarr.llx_product.barcode"] == "accept"
    assert p["match:odoo.product_product.barcode>woo.wp_wc_product_meta_lookup.global_unique_id"] == "accept"


# ------------------------------------------------------------------------------------------------ the pages
def test_the_five_have_a_page_each_and_the_guide_links_it():
    """The parts, the words and the first step of a page are asked for in tests/test_syspage1_system_pages.py."""
    from fabric_backend import system_pages
    from test_sysdoc1_systems import BANNED
    guide = (S.DIR.parents[2] / "docs" / "SOURCE-CARDS-3.md").read_text(encoding="utf-8")
    pages = {s["slug"]: s for s in system_pages.systems() if s["slug"] in {n.lower() for n in NEW}}
    assert sorted(pages) == sorted(n.lower() for n in NEW)
    assert {k: s["kind"] for k, s in pages.items()} == {"odoo": "erp", "dolibarr": "erp", "woocommerce": "shop", "stripe": "payment", "adyen": "payment"}
    for s in pages.values():
        assert f"(systems/{s['repo']})" in guide and S.FLAG in s["switch"], s["slug"]
    prose = re.sub(r"https?://\S+|\([^)]*\.md[^)]*\)", "", guide)
    assert not [b for b in BANNED if re.search(b, prose, re.IGNORECASE)]
