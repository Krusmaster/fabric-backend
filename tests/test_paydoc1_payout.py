"""PAYDOC1: what Stripe's and Adyen's own documentation says, read 29 December 2026, held against the cards, the decimals, the
document link and the invented payout batch (card3_demos). No network."""
from __future__ import annotations

import json
import re
from decimal import Decimal as D

import pytest
from test_sys5_totals import INFO, Dax, _of

from fabric_backend import card3_demos as demo, document_links, evidence, ingest_plan as ip, multi_system_demo, semantic_model as sm, source_cards3 as S
from fabric_backend.infer import plan as infer_plan

ZERO_STRIPE = "BIF CLP DJF GNF JPY KMF KRW MGA PYG RWF VND VUV XAF XOF XPF"       # https://docs.stripe.com/currencies
ADYEN = {2: "CLP ISK EUR SEK", 0: "CVE DJF GNF IDR JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF", 3: "BHD IQD JOD KWD LYD OMR TND"}   # .../currency-codes


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(S.FLAG, "1")


def _rows(table: str, tables: dict | None = None) -> list[dict]:
    cols, _, rows = (tables or demo.adyen())[table]
    return [dict(zip(cols, r)) for r in rows]


# ------------------------------------------------------------------------------------------------ decimals
def test_the_decimals_are_the_ones_each_provider_lists():
    assert {c for c in ZERO_STRIPE.split() if S.decimals("stripe", c)} == set()
    assert [S.decimals("stripe", c) for c in ("ISK", "UGX", "HUF", "TWD")] == [2, 2, 2, 2]        # no decimals, or none in a payout, and still written with two
    for n, codes in ADYEN.items():
        assert {c: S.decimals("adyen", c) for c in codes.split()} == dict.fromkeys(codes.split(), n)


def test_the_cards_name_the_same_currencies_as_the_divisors():
    facts = {c: json.loads((S.DIR / f"{c}.json").read_text(encoding="utf-8"))["facts"] for c in ("stripe", "adyen")}
    none = lambda says: set(re.findall(r"[A-Z]{3}", re.search(r"(?:Without decimals|None): ([^.]*)", says).group(1)))      # noqa: E731
    assert none(facts["stripe"]["currencies"]["says"]) == set(ZERO_STRIPE.split())
    assert none(facts["adyen"]["decimals"]["says"]) == set(ADYEN[0].split())
    assert not any(f["unverified"] for c in facts.values() for f in c.values())                   # nothing second hand is left on the two cards


# ------------------------------------------------------------------------------------------------ the webhook
def test_an_event_is_known_by_its_reference_and_its_code(on):
    """A refund that failed has the refund's own pspReference; a second delivery has the same code too and another date."""
    t = demo.adyen()
    cols, kinds, rows = t["notification_items"]

    def unique(key, more=()):
        s, execute = multi_system_demo.sqlite(data={"adyen": {**t, "notification_items": (cols, kinds, [*rows, *more])}})
        return evidence.validate(infer_plan(s, keys={"notification_items": key}), execute)["keys"][0]["verdict"].startswith("unique in all")
    key = next(o for o in ip.cards()["adyen"]["objects"] if o["id"] == "notification_items")["key"]
    assert key == ["pspReference", "eventCode"] and unique(key) and not unique(["pspReference"])
    again = list(rows[0])
    again[cols.index("eventDate")] = "2026-11-02T10:00:00+01:00"
    assert not unique(key, [tuple(again)])


def test_the_order_finds_the_payment_and_not_its_refund(on):
    """The number a shop keeps is the authorisation's: the link reads those rows only, so a refund and its failure on one reference do not stop it."""
    s, execute = demo.sqlite(("adyen", "woo"))
    cs = {c["id"]: c for c in document_links.count(s, execute)["candidates"]}
    c = cs["dlink:woo.wp_wc_orders.transaction_id>adyen.notification_items.pspReference"]
    card = document_links.card(c)
    assert card["offer"] == "accept" and any("only the rows with eventCode AUTHORISATION" in x for x in card["evidence"])
    assert c["counts"]["target_rows"] == sum(r["eventCode"] == "AUTHORISATION" for r in _rows("notification_items"))
    assert "'AUTHORISATION'" in document_links.build_spec([{**card, "review": "accepted"}])["statements"][0][1]
    c = {**c, "to": {k: v for k, v in c["to"].items() if k != "rows"}}                                # without it, the shared reference is on two rows
    assert next(iter(execute(document_links.count_sql(c))))["target_duplicated"] == 1


def test_other_systems_documents_are_read_whole():
    assert not any(d.get("rows") for d in document_links.DOCUMENTS)
    assert [d["system"] for d in S.DOCUMENTS if d.get("rows")] == ["adyen"]


# ------------------------------------------------------------------------------------------------ the payout
def _measures(rename=str):
    t = demo.adyen()
    names, kinds, rows = t["settlement_details"]
    names = [rename(n) for n in names]
    s, execute = multi_system_demo.sqlite(data={"adyen": {**t, "settlement_details": (names, kinds, rows)}})
    p = infer_plan(s)
    got = sm.draft(p, INFO, validation=evidence.validate(p, execute))["summary"]["measures"]
    return got, Dax({"settlement_details": [dict(zip(names, r)) for r in rows]}, [])


@pytest.mark.parametrize("rename", [str, lambda n: re.sub(r"[^A-Za-z]", "_", n), lambda n: re.sub(r"[^a-z]+", "_", n.lower()).strip("_")],
                         ids=["titles", "underscores", "snake"])
def test_net_credits_less_net_debits_are_the_payout_per_currency(on, rename):
    measures, dax = _measures(rename)
    total = lambda c, cur: dax.value(_of(measures, "settlement_details", rename(c))["expression"], "settlement_details", {rename("Net Currency"): cur})      # noqa: E731
    for cur, payout in demo.PAYOUTS.items():
        row = [r for r in _rows("settlement_details") if r["Type"] == "MerchantPayout" and r["Net Currency"] == cur]
        assert total("Net Credit (NC)", cur) - total("Net Debit (NC)", cur) == payout == row[0]["Net Debit (NC)"] and len(row) == 1
    assert dax.value(_of(measures, "settlement_details", rename("Net Debit (NC)"))["expression"], "settlement_details", {}) is None     # two currencies


def test_the_batch_is_the_shape_the_documentation_gives():
    costs = ("Commission (NC)", "Markup (NC)", "Scheme Fees (NC)", "Interchange (NC)")
    rows, events = _rows("settlement_details"), {(r["pspReference"], r["eventCode"]): r for r in _rows("notification_items")}
    for cur in demo.PAYOUTS:                                                                      # with its payout a batch is zero
        assert sum((r["Net Credit (NC)"] or 0) - (r["Net Debit (NC)"] or 0) for r in rows if r["Net Currency"] == cur) == 0
    for r in rows:
        assert r["Commission (NC)"] is None or not any(r[c] for c in costs[1:])                   # one way to charge or the other
        cost = sum((r[c] or D(0) for c in costs), D(0))
        if r["Psp Reference"] is None:
            assert r["Type"] in ("Fee", "MerchantPayout") and cost == 0
            continue
        side = "Debit" if r["Gross Debit (GC)"] else "Credit"
        assert r[f"Net {side} (NC)"] == r[f"Gross {side} (GC)"] + (cost if side == "Debit" else -cost)
        code = {"Settled": "CAPTURE", "Refunded": "REFUND", "RefundFailed": "REFUND_FAILED", "Chargeback": "CHARGEBACK"}[r["Type"]]
        event = events[r["Modification Reference"], code]                                         # the references change places
        assert event["originalReference"] == r["Psp Reference"] and event["merchantReference"] == r["Merchant Reference"]
        assert D(event["amount_value"]) / 10 ** S.decimals("adyen", event["amount_currency"]) == r[f"Gross {side} (GC)"]


def test_a_join_to_the_payments_does_not_add_up():
    rows = [r for r in _rows("settlement_details") if r["Net Currency"] == "EUR" and r["Psp Reference"]]
    assert sum((r["Net Credit (NC)"] or 0) - (r["Net Debit (NC)"] or 0) for r in rows) == demo.PAYOUTS["EUR"] + 12      # the fee row is lost


def test_the_plan_names_the_report_and_says_that_it_has_no_key(on):
    s = ip.build("Payouts in the ledger from Adyen")["systems"][0]
    o = {x["object"]: x for x in s["objects"]}["settlement_details"]
    t = {x["object"]: x for x in s["table_list"]["tables"]}["settlement_details"]
    assert o["key"] == [] and "keyColumns" not in t and t["full_load_only"].startswith("Adyen's documentation names no column")
    assert not [u for u in ip.build("Payouts in the ledger from Adyen and Stripe")["unverified"] if u.startswith(("Adyen", "Stripe"))]


# ------------------------------------------------------------------------------------------------ Stripe's export
def _export() -> dict:
    """The export's names as Stripe's query pages write them; invented rows, amounts left out."""
    t = lambda cols, *rows: (cols.split(), ["string"] * len(cols.split()), list(rows))            # noqa: E731
    return {"customers": t("id email", ("cus_1", "a@alpha.example"), ("cus_2", "b@bravo.example")), "charges": t("id customer_id status", ("ch_1", "cus_1", "succeeded"), ("ch_2", "cus_2", "succeeded")),
            "refunds": t("id charge_id balance_transaction_id", ("re_1", "ch_1", "txn_2"), ("re_2", "ch_2", "txn_3")), "transfers": t("id date", ("po_1", "2026-11-05"), ("po_2", "2026-11-06")),
            "balance_transactions": t("id source_id automatic_transfer_id type", ("txn_1", "ch_1", "po_1", "charge"), ("txn_2", "re_1", "po_1", "refund"), ("txn_3", "re_2", "po_2", "refund"))}


def test_the_exports_names_give_the_same_links_with_the_switch_off_and_on(monkeypatch):
    s, execute = multi_system_demo.sqlite(data={"stripe": _export()})
    links = lambda p: {(r.source, r.source_cols[0], r.target) for r in p.relationships}            # noqa: E731
    want = {("charges", "customer_id", "customers"), ("refunds", "charge_id", "charges"), ("refunds", "balance_transaction_id", "balance_transactions"),
            ("balance_transactions", "automatic_transfer_id", "transfers")}
    monkeypatch.delenv(S.FLAG, raising=False)
    p = infer_plan(s)
    assert links(p) == want and not any(r["orphans"] for r in evidence.validate(p, execute)["relationships"])
    monkeypatch.setenv(S.FLAG, "1")                                                               # FIX7: with it on, three of the four were gone
    p = infer_plan(s)
    assert links(p) == want and not any(r["orphans"] for r in evidence.validate(p, execute)["relationships"])
