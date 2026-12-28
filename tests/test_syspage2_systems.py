"""SYSPAGE2 (28 December 2026): the examples on the pages in docs/systems/ for the systems of KRUSGRAPH_SOURCE_CARDS2, run
through the engine on invented rows (tests/fixtures/system_rows.py): the plan, the counts against SQLite and the doubled
totals. Each page quotes the numbers here. No network; nothing is called in Fabric or in any of the systems."""
import re
from pathlib import Path

import pytest

from fabric_backend import amounts, card_masters, concept_masters, cross_match as X, evidence, infer, ingest_plan as ip
from fabric_backend import multi_system_demo as M, source_cards2 as S
from fixtures.system_rows import SYSTEMS

PAGES = Path(__file__).resolve().parent.parent / "docs" / "systems"
PAGE = {"shopify": "SHOPIFY", "pipedrive": "PIPEDRIVE", "superoffice": "SUPEROFFICE", "visma_net": "VISMA-NET", "spiris": "SPIRIS",
        "visma_business": "VISMA-BUSINESS", "netsuite": "NETSUITE"}


@pytest.fixture(autouse=True)
def switches(monkeypatch):
    for f in (S.FLAG, card_masters.FLAG, concept_masters.FLAG):
        monkeypatch.setenv(f, "1")


def _run(cid: str, **kw):
    s, ex = M.sqlite(data={cid: SYSTEMS[cid]})
    p = infer.plan(s, execute=ex, profile=True, **kw)
    return p, evidence.validate(p, ex), ex


def _links(p) -> set[str]:
    return {f"{r.source}.{'+'.join(r.source_cols)} -> {r.target}" for r in p.relationships}


def _one(ex, sql: str):
    return ex.connection.execute(sql).fetchone()[0]


def _said(cid: str, *numbers):
    """The page quotes each number (1,000 as the page writes it)."""
    text = (PAGES / f"{PAGE[cid]}.md").read_text(encoding="utf-8")
    for n in numbers:
        assert re.search(rf"(?<![\d,]){re.escape(f'{n:,.0f}')}(?![\d,])", text), (cid, n)


def _repeats(p, ex) -> dict[str, float]:
    return {f"{f['header']} on {f['line']}": f["rows_per_header"]["avg_lines"] for f in amounts.check(p, ex)["findings"]
            if isinstance(f["rows_per_header"], dict)}


def test_shopify_the_plan_and_the_five_totals():
    p, v, ex = _run("shopify")
    assert _links(p) == {"orders.customer_id -> customers", "line_items.order_id -> orders", "line_items.variant_id -> variants",
                         "variants.product_id -> products", "transactions.order_id -> orders", "transactions.parent_id -> transactions"}
    assert v["summary"] == "6 of 6 keys unique, 6 of 6 relationships hold without orphans"
    assert _repeats(p, ex)["orders on line_items"] == 1.4
    placed = _one(ex, "SELECT SUM(total_price) FROM shopify.orders")
    joined = _one(ex, "SELECT SUM(o.total_price) FROM shopify.line_items l JOIN shopify.orders o ON o.id = l.order_id")
    real = "test = 0 AND cancelled_at IS NULL"
    kept = _one(ex, f"SELECT SUM(total_price) FROM shopify.orders WHERE {real}")
    now = _one(ex, f"SELECT SUM(current_total_price) FROM shopify.orders WHERE {real}")
    paid = _one(ex, "SELECT SUM(amount) FROM shopify.transactions WHERE kind <> 'refund'")
    once = _one(ex, "SELECT SUM(amount) FROM shopify.transactions WHERE kind IN ('capture', 'sale')")
    assert (placed, joined, kept, now, paid, once) == (12549, 14349, 2300, 2100, 3300, 2300)
    _said("shopify", placed, joined, kept, now, paid, once)


def test_shopify_two_skus_that_differ_in_case_are_two_variants():
    assert _one(_run("shopify")[2], "SELECT COUNT(DISTINCT sku) FROM shopify.variants") == 2


def test_pipedrive_the_value_of_a_deal_repeats_on_its_products():
    p, v, ex = _run("pipedrive")
    assert _links(p) == {"deals.org_id -> organizations", "deal_products.deal_id -> deals", "deal_products.product_id -> products"}
    assert v["summary"] == "4 of 4 keys unique, 3 of 3 relationships hold without orphans"
    assert _repeats(p, ex) == {"deals on deal_products": 1.25}
    every = _one(ex, "SELECT SUM(value) FROM pipedrive.deals")
    won = _one(ex, "SELECT SUM(value) FROM pipedrive.deals WHERE status = 'won' AND currency = 'SEK'")
    joined = _one(ex, "SELECT SUM(d.value) FROM pipedrive.deal_products l JOIN pipedrive.deals d ON d.id = l.deal_id "
                      "WHERE d.status = 'won' AND d.currency = 'SEK'")
    assert (every, won, joined) == (22000, 10000, 20000)
    _said("pipedrive", every, won, joined)


@pytest.mark.parametrize("extra", ["people_count open_deals_count", "is_deleted website"], ids=["v1", "v2"])
def test_pipedrive_the_organisations_are_the_master_from_either_version_of_the_api(extra):
    """The card asked for API v1's counters, which the organisation of API v2 does not have."""
    from test_card2_source_cards import _landed
    cols = ["id", "name", "owner_id", "add_time", "update_time", "visible_to", *extra.split()]
    side = X.sides(_landed({"pd": {"organizations": cols}}))["pd"]
    assert side["system"] == "Pipedrive" and side["name"][1] == "name"


def test_superoffice_the_history_repeats_a_sale():
    p, v, ex = _run("superoffice")
    assert _links(p) == {"sale.contact_id -> contact", "SaleHist.sale_id -> sale", "SaleHist.contact_id -> contact"}
    assert v["summary"] == "3 of 3 keys unique, 3 of 3 relationships hold without orphans"
    assert _repeats(p, ex) == {"sale on SaleHist": 2.0}
    sold = _one(ex, "SELECT SUM(amount) FROM superoffice.sale WHERE status = '2'")
    both = sold + _one(ex, "SELECT SUM(amount) FROM superoffice.SaleHist")
    assert (sold, both) == (11000, 26000)
    _said("superoffice", sold, both)


def test_superoffice_a_deleted_company_keeps_a_live_one_out_of_the_match():
    """The database's names are the same master as the API's (`match_also`), and the deleted copy of Bravo AB counts."""
    s, ex = M.sqlite(data={k: SYSTEMS[k] for k in ("superoffice", "spiris")})
    c = next(c for c in X.count(s, ex)["candidates"] if c["rule"] == "M1")
    assert (c["from"]["column"], c["to"]["column"], c["counts"]["b_found"], c["counts"]["joined"]) == ("orgNr", "CorporateIdentityNumber", 2, 1)
    assert c["counts"]["warnings"] == ["1 spiris.customers row shares an identifier with more than one superoffice.contact row: never joined"]
    ex.connection.execute("DELETE FROM superoffice.contact WHERE deleted <> '0'")
    c = next(c for c in X.count(s, ex)["candidates"] if c["rule"] == "M1")
    assert c["counts"]["joined"] == 2 and c["counts"]["warnings"] == []


def test_superoffice_needs_the_second_master_for_its_database(monkeypatch):
    s, _ = M.sqlite(data={"superoffice": SYSTEMS["superoffice"], "spiris": SYSTEMS["spiris"]})
    assert set(X.sides(s)) == {"superoffice", "spiris"} and X.sides(s)["superoffice"]["key"] == ["contact_id"]
    monkeypatch.delenv(S.FLAG)
    assert X.sides(s) == {}


def test_superoffice_on_your_own_sql_server_is_mirrored_and_the_cloud_is_read_by_its_api():
    plan = lambda has: ip.build("Pipeline per customer in SuperOffice", has=has)["systems"][0]
    assert (plan([])["route"]["rule"], plan(["sql_on_premises"])["route"]["rule"]) == ("I7", "I4")
    assert [o["object"] for o in plan([])["objects"]] == ["Contact", "Sale"]


def test_visma_net_the_ledger_holds_a_payment_next_to_its_invoice():
    p, v, ex = _run("visma_net")
    assert p.keys["customerdocument"] == (["documentType", "referenceNumber"], "K6")      # one number, two document types
    assert p.keys["customer"][0] == ["internalId"] and _links(p) == set()                 # the customer number has to be named
    link = [{"source": "customerdocument", "source_cols": ["customer"], "target": "customer", "target_cols": ["number"]}]
    p, v, ex = _run("visma_net", keys={"customer": ["number"]}, confirmed=link)
    assert v["summary"] == "2 of 2 keys unique, 1 of 1 relationships hold without orphans"
    every = _one(ex, "SELECT SUM(amount) FROM visma_net.customerdocument")
    net = _one(ex, "SELECT SUM(CASE documentType WHEN 'Invoice' THEN amount WHEN 'CreditNote' THEN -amount ELSE 0 END) "
                   "FROM visma_net.customerdocument WHERE status <> 'Hold'")
    unpaid = _one(ex, "SELECT SUM(balance) FROM visma_net.customerdocument")
    owed = _one(ex, "SELECT SUM(balance) FROM visma_net.customerdocument WHERE status = 'Open'")
    assert (every, net, unpaid, owed) == (4050, 1250, 1050, 250)
    _said("visma_net", every, net, unpaid, owed)


def test_spiris_vat_and_currency_in_one_column():
    p, v, ex = _run("spiris")
    assert _links(p) == {"customerinvoices.CustomerId -> customers"}
    assert v["summary"] == "2 of 2 keys unique, 1 of 1 relationships hold without orphans"
    every = _one(ex, "SELECT SUM(TotalAmountInvoiceCurrency) FROM spiris.customerinvoices")
    sek = _one(ex, "SELECT SUM(TotalAmountInvoiceCurrency - VatAmountInvoiceCurrency) FROM spiris.customerinvoices WHERE CurrencyCode = 'SEK'")
    assert (every, sek) == (3850, 3000)
    _said("spiris", every, sek)
    assert X.identifier_of("EdiGlnNumber") == "GLN"


def test_visma_business_customers_and_suppliers_share_a_table():
    p, v, ex = _run("visma_business")
    assert p.keys["Actor"] == (["CustNo", "SupNo"], "K6") and _links(p) == {"OrdLn.OrdNo -> Ord"}    # no link from the order
    assert _one(ex, "SELECT COUNT(*) FROM visma_business.Actor WHERE CustNo = '0'") == 2
    every = _one(ex, "SELECT SUM(Amount) FROM visma_business.OrdLn")
    sales = _one(ex, "SELECT SUM(l.Amount) FROM visma_business.OrdLn l JOIN visma_business.Ord o ON o.OrdNo = l.OrdNo WHERE o.TrTp = '1'")
    assert (every, sales) == (2400, 1500)
    _said("visma_business", every, sales)
    # the customers alone: the number is a key and the order finds its customer
    ts = dict(SYSTEMS["visma_business"])
    cols, kinds, rows = ts["Actor"]
    ts["Actor"] = (cols, kinds, [r for r in rows if r[0] != "0"])
    s, ex = M.sqlite(data={"visma_business": ts})
    link = [{"source": "Ord", "source_cols": ["CustNo"], "target": "Actor", "target_cols": ["CustNo"]}]
    p = infer.plan(s, keys={"Actor": ["CustNo"]}, confirmed=link, execute=ex, profile=True)
    v = evidence.validate(p, ex)
    assert next(k for k in v["keys"] if k["table"] == "Actor")["verdict"] == "unique in all 3 rows"
    assert next(r for r in v["relationships"] if r["source"] == "Ord")["orphans"] == 1       # the purchase order


def test_netsuite_the_links_have_to_be_confirmed_and_the_main_line_doubles():
    p, v, ex = _run("netsuite")
    assert _links(p) == set() and p.ambiguous == []                       # LINKR1: tranid is the document's own number
    assert {(x["source"], x["source_cols"][0], x["target"]) for x in p.proposed} >= {
        ("transaction", "entity", "customer"), ("transactionline", "transaction", "transaction")}    # offered, not applied
    link = [{"source": "transaction", "source_cols": ["entity"], "target": "customer", "target_cols": ["id"]},
            {"source": "transactionline", "source_cols": ["transaction"], "target": "transaction", "target_cols": ["id"]}]
    p, v, ex = _run("netsuite", confirmed=link)
    assert v["summary"] == "3 of 3 keys unique, 2 of 2 relationships hold without orphans"
    assert _repeats(p, ex) == {"transaction on transactionline": 2.5}
    lines = _one(ex, "SELECT SUM(amount) FROM netsuite.transactionline")
    items = _one(ex, "SELECT SUM(amount) FROM netsuite.transactionline WHERE mainline = 'F' AND taxline = 'F'")
    heads = _one(ex, 'SELECT SUM(foreigntotal) FROM netsuite."transaction"')
    invoiced = _one(ex, 'SELECT SUM(foreigntotal) FROM netsuite."transaction" WHERE type = \'CustInvc\'')
    assert (lines, items, heads, invoiced) == (3500, 1500, 3000, 1750)
    _said("netsuite", lines, items, heads, invoiced)


def test_peppol_a_credit_note_is_taken_away():
    from fabric_backend import peppol
    from fixtures import one_company as O
    rows = peppol.flatten(O.files()["peppol"])["tables"]["PEPPOL_INVOICE"]
    every = sum(r["PAYABLE_AMOUNT"] for r in rows)
    net = sum(r["PAYABLE_AMOUNT"] * r["SIGN"] for r in rows)
    assert (len(rows), every, net) == (6, 9425, 8925)
    page = (PAGES / "PEPPOL.md").read_text(encoding="utf-8")
    assert "| 9,425 |" in page and "| 8,925 |" in page


def test_the_examples_name_only_columns_of_the_cards_or_say_they_are_assumed():
    """Each column of an example is in its card's facts, or is one the fixture and the page say was assumed or added."""
    added = {"shopify": {"customer_id", "variant_id"}, "visma_business": {"CustNo", "Amount"},
             "netsuite": {"transaction", "amount", "companyname"}, "superoffice": set(),
             "spiris": set(), "visma_net": set(), "pipedrive": set()}
    skip = {"id", "heading"}
    for cid, tables in SYSTEMS.items():
        says = " ".join(f["says"] for f in S._load()[cid]["facts"].values())
        names = {c for cols, _, _ in tables.values() for c in cols} - skip - added[cid]
        missing = {n for n in names if not re.search(rf"(?<![A-Za-z_]){re.escape(n)}(?![A-Za-z_])", says)}
        assert not missing, (cid, missing)
        page = (PAGES / f"{PAGE[cid]}.md").read_text(encoding="utf-8")
        assert all(f"`{n}`" in page or f".{n}`" in page for n in added[cid]), (cid, added[cid])
        assert not added[cid] or "assumed" in page or "added" in page, cid
