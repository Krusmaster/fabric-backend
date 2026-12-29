"""SYS5 (28 December 2026): invented rows for the five systems of sources/cards3/ (Odoo, Stripe, Adyen, WooCommerce and
Dolibarr), with planted errors and an answer key (docs/SOURCE-CARDS-3.md). Table and column names are the ones the source
cards say were read; every company, person, number and amount is made up. Nothing here reads a switch or connects to anything.

    tables(schemas)  -> {schema: {table: (columns, types, rows)}}
    sqlite(schemas)  -> (Schema, execute) over those rows
    ANSWER           -> what the totals must be, worked out here from the story and not from the engine
    TRAPS            -> what the plain sum of the same column gives instead

The story: the Odoo database holds two companies. Company 1 sells for SEK and is paid by Stripe; twelve posted customer
invoices of 1,000, 2,000 ... 12,000 before 25 % tax. The web shop runs on WooCommerce and is paid through Adyen, in EUR.
A third company keeps its books in Dolibarr, in CHF.
"""
from __future__ import annotations

import json
from decimal import Decimal as D

SCHEMAS = ("odoo", "stripe", "adyen", "woo", "dolibarr")
NAMES = ("Alpha AB", "Beta GmbH", "Gamma AG", "Delta Oy", "Epsilon AS", "Zeta ApS", "Eta AB", "Theta GmbH", "Iota SA", "Kappa AB",
         "Lambda AG", "My Handel AB")
N = 12
DAY = "2026-11-{:02d}"
TAX = D("0.25")


def _vat(i: int) -> str:
    return f"SE5590{i:06d}01"


def _t(cols: str, kinds: str, rows: list[tuple]) -> tuple:
    """`kinds`: one letter per column: i bigint, s string, d decimal, b boolean, t date."""
    names = {"i": "bigint", "s": "string", "d": "decimal(18,2)", "b": "boolean", "t": "date"}
    out = (cols.split(), [names[k] for k in kinds], rows)
    assert all(len(r) == len(out[0]) == len(out[1]) for r in rows), cols
    return out


def _gtin(i: int) -> str:
    from .concept_masters import gtin_check_digit
    body = f"73500{i:07d}"
    return body + str(gtin_check_digit(body))


# ------------------------------------------------------------------------------------------------ Odoo
def _intent(i: int) -> str:
    return f"pi_3Nordlys{i:04d}xQ"


def odoo() -> dict:
    partners = [(1, "Nordlyset Handel AB", None, "SE559900000101", "559900-0001", True, None, 1, 0, 0, None, None),
                (2, "Nordlyset Handel GmbH", None, "DE999999999", None, True, None, 2, 0, 0, None, None)]
    for i, n in enumerate(NAMES, 3):                                  # the customers; number 5 also sells to us
        partners.append((i, n, f"C{i:04d}", "/" if i == 14 else _vat(i), f"5590{i:02d}-{i:04d}", True, None, i, 1, 1 if i == 5 else 0,
                         f"info@{n.split()[0].lower()}.example", None))
    partners += [(15, "Omega Papper AB", "S0001", _vat(15), "559015-0015", True, None, 15, 0, 1, "info@omega.example", None),
                 (16, "Kim Exempel", None, None, None, False, 3, 3, 0, 0, "kim@alpha.example", None)]
    out = {
        "res_currency": _t("id name rounding decimal_places", "isdi", [(1, "SEK", D("0.01"), 2), (2, "EUR", D("0.01"), 2), (3, "JPY", D(1), 0)]),
        "res_company": _t("id name partner_id currency_id parent_id", "isiii", [(1, "Nordlyset Handel AB", 1, 1, None), (2, "Nordlyset Handel GmbH", 2, 2, 1)]),
        "res_partner": _t("id name ref vat company_registry is_company parent_id commercial_partner_id customer_rank supplier_rank email website company_id",
                          "issssbiiiissi", [(*p[:5], p[5], *p[6:11], f"https://{p[10].split(chr(64))[1]}" if p[10] and p[5] else None, p[11]) for p in partners]),
        "product_template": _t("id name default_code list_price company_id active", "issdib",
                               [(i, json.dumps({"en_US": f"Desk {i}"}), None if i == 1 else f"DESK-{i:03d}", D(100 * i), None, True) for i in range(1, 6)]),
        "product_product": _t("id product_tmpl_id default_code barcode active", "iissb",
                              [(21, 1, "DESK-001-W", _gtin(21), True), (22, 1, "DESK-001-B", _gtin(22), True)]
                              + [(21 + i, i, f"DESK-{i:03d}", _gtin(21 + i), True) for i in range(2, 6)]),
        "account_journal": _t("id name code type company_id", "isssi", [(1, '{"en_US": "Sales"}', "INV", "sale", 1), (2, '{"en_US": "Purchases"}', "BILL", "purchase", 1),
                                                                        (3, '{"en_US": "Bank"}', "BNK1", "bank", 1), (4, '{"en_US": "Sales"}', "INV", "sale", 2),
                                                                        (5, '{"en_US": "Miscellaneous"}', "MISC", "general", 1)]),
        "account_account": _t("id name account_type active", "issb", [(1, '{"en_US": "Receivable"}', "asset_receivable", True), (2, '{"en_US": "Sales"}', "income", True),
                                                                      (3, '{"en_US": "Tax"}', "liability_current", True), (4, '{"en_US": "Payable"}', "liability_payable", True),
                                                                      (5, '{"en_US": "Goods"}', "expense", True), (6, '{"en_US": "Rent"}', "expense", True)]),
    }
    orders, order_lines, rel, moves, lines = [], [], [], [], []

    def move(mid, name, kind, state, company, partner, untaxed, day, journal, ref=None, origin=None, reverses=None, parts=(1,)):
        """One document with its product, tax and payment term lines; the signs are the ones the card says Odoo stores."""
        tax = D(0) if kind == "entry" else untaxed * TAX
        total = untaxed + tax
        side = {"out_invoice": 1, "out_refund": -1, "in_invoice": -1, "in_refund": 1, "entry": 1}[kind]
        cur = 1 if company == 1 else 2
        moves.append((mid, name, ref, DAY.format(day), state, kind, journal, company, partner, DAY.format(day), name if kind == "out_invoice" else None, cur, untaxed, tax,
                      total, side * untaxed, side * total, origin, reverses, "paid" if state == "posted" and kind == "out_invoice" and mid <= 10 else "not_paid"))
        sales = kind.startswith("out")
        goods, debt = (2, 1) if sales else (5, 4)
        share = sum(parts)
        for k, p in enumerate(parts):
            part = untaxed * p / share
            lines.append((len(lines) + 1, mid, 6 if kind == "entry" else goods, partner, None if kind == "entry" else 21 + (mid + k) % 6, company, cur, "product", state,
                          D(0 if kind == "entry" else p), part, max(-side * part, D(0)), max(side * part, D(0)), -side * part))
        if tax:
            lines.append((len(lines) + 1, mid, 3, partner, None, company, cur, "tax", state, D(0), D(0), max(-side * tax, D(0)), max(side * tax, D(0)), -side * tax))
        lines.append((len(lines) + 1, mid, debt, partner, None, company, cur, "payment_term", state, D(0), D(0), max(side * total, D(0)), max(-side * total, D(0)), side * total))

    for i in range(1, N + 1):
        untaxed, partner = D(1000 * i), 2 + i
        orders.append((i, f"S{i:05d}", 1, partner, "sale", f"PO-{700 + i}", DAY.format(i), 1, untaxed, untaxed * TAX, untaxed * (1 + TAX), "invoiced"))
        for k, p in enumerate((1, 3)):
            order_lines.append((len(order_lines) + 1, i, 21 + (i + k) % 6, D(p), untaxed / 4, untaxed * p / 4, None, 1))
        first = len(lines)
        move(i, f"INV/2026/{i:05d}", "out_invoice", "posted", 1, partner, untaxed, i, 1, origin=f"S{i:05d}", parts=(1, 3))
        rel += [(2 * i - 1, lines[first][0]), (2 * i, lines[first + 1][0])]
    order_lines.append((len(order_lines) + 1, 1, None, D(0), D(0), D(0), "line_section", 1))
    move(13, "RINV/2026/00001", "out_refund", "posted", 1, 4, D(500), 14, 1, ref="Reversal of: INV/2026/00002", reverses=2)      # planted: a credit note, stored positive
    move(14, "RINV/2026/00002", "out_refund", "posted", 1, 14, D(12000), 15, 1, ref="Reversal of: INV/2026/00012", reverses=12)
    move(15, None, "out_invoice", "draft", 1, 6, D(7000), 16, 1)                                                                 # planted: a draft
    move(16, "INV/2026/00013", "out_invoice", "cancel", 1, 7, D(9000), 16, 1)                                                    # planted: a cancelled invoice
    move(17, "BILL/2026/00001", "in_invoice", "posted", 1, 15, D(4000), 17, 2)                                                   # planted: supplier documents, same table
    move(18, "BILL/2026/00002", "in_invoice", "posted", 1, 5, D(1500), 18, 2)
    move(19, "RBILL/2026/00001", "in_refund", "posted", 1, 15, D(400), 19, 2, reverses=17)
    move(20, "MISC/2026/00001", "entry", "posted", 1, None, D(3000), 20, 5)                                                      # planted: a journal entry, same table
    move(21, "INV/2026/00001", "out_invoice", "posted", 2, 5, D(800), 5, 4)                                                      # planted: another company, the same number, EUR
    move(22, "INV/2026/00002", "out_invoice", "posted", 2, 8, D(200), 6, 4)
    out["sale_order"] = _t("id name company_id partner_id state client_order_ref date_order currency_id amount_untaxed amount_tax amount_total invoice_status", "isiisstiddds", orders)
    out["sale_order_line"] = _t("id order_id product_id product_uom_qty price_unit price_subtotal display_type currency_id", "iiidddsi", order_lines)
    out["account_move"] = _t("id name ref date state move_type journal_id company_id partner_id invoice_date payment_reference currency_id amount_untaxed amount_tax amount_total "
                             "amount_untaxed_signed amount_total_signed invoice_origin reversed_entry_id payment_state", "isstssiiitsidddddsis", moves)
    out["account_move_line"] = _t("id move_id account_id partner_id product_id company_id currency_id display_type parent_state quantity price_subtotal debit credit balance",
                                  "iiiiiiissddddd", lines)
    out["sale_order_line_invoice_rel"] = _t("order_line_id invoice_line_id", "ii", rel)
    out["payment_transaction"] = _t("id reference provider_reference amount currency_id partner_id company_id state", "issdiiis",
                                    [(i, f"INV/2026/{i:05d}", _intent(i), D(1250 * i), 1, 2 + i, 1, "done") for i in range(1, N + 1)]
                                    + [(13, "INV/2026/00005-1", None, D(6250), 1, 7, 1, "error")])
    return out


# ------------------------------------------------------------------------------------------------ Stripe
def stripe() -> dict:
    """Amounts in the smallest currency unit, in the currency's own column. Fees are 2 % in this story."""
    now, cus = 1793500000, lambda i: f"cus_Nord{i:03d}"
    customers = [(cus(i), n, f"info@{n.split()[0].lower()}.example", json.dumps({"odoo_partner": 2 + i})) for i, n in enumerate(NAMES, 1)]
    intents, charges, refunds, balance, invoices, credits, items = [], [], [], [], [], [], []

    def booked(source, kind, amount, fee):
        balance.append((f"txn_{len(balance) + 1:04d}", amount, fee, amount - fee, "sek", source, kind, now + 86400))
        return balance[-1][0]
    for i in range(1, N + 1):
        amount = 125000 * i
        intents.append((_intent(i), amount, amount, "sek", cus(i), f"ch_{i:04d}", "succeeded", now + i))
        charges.append((f"ch_{i:04d}", amount, "sek", cus(i), _intent(i), booked(f"ch_{i:04d}", "charge", amount, amount // 50), "succeeded", 125000 if i == 4 else 0, now + i))
    intents.append(("pi_3NordlysJPYxQ", 30000, 30000, "jpy", cus(1), "ch_0013", "succeeded", now + 13))                         # planted: yen have no decimals
    charges.append(("ch_0013", 30000, "jpy", cus(1), "pi_3NordlysJPYxQ", booked("ch_0013", "charge", 210000, 4200), "succeeded", 0, now + 13))
    intents.append(("pi_3NordlysFAILxQ", 625000, 0, "sek", cus(5), "ch_0014", "requires_payment_method", now + 14))              # planted: a failed charge, with its amount
    charges.append(("ch_0014", 625000, "sek", cus(5), "pi_3NordlysFAILxQ", None, "failed", 0, now + 14))
    refunds.append(("re_0001", 125000, "sek", "ch_0004", _intent(4), booked("re_0001", "refund", -125000, 0), "succeeded", now + 20))
    booked("fee_0001", "stripe_fee", -5000, 0)
    net = sum(b[3] for b in balance)
    payouts = [("po_0001", net, "sek", booked("po_0001", "payout", -net, 0), "paid", now + 90000)]
    for i in range(1, 5):                                              # Stripe's own invoices: another number series
        status = ("paid", "open", "void", "draft")[i - 1]
        invoices.append((f"in_{i:04d}", f"NORD-{i:04d}", cus(i), "sek", status, 50000 * i, 62500 * i, now + i))
        items.append((f"il_{i:04d}", f"in_{i:04d}", 50000 * i, "sek", 1))
    credits += [("cn_0001", "NORD-0001-CN-01", "in_0001", cus(1), "sek", 12500, "issued", now + 30),
                ("cn_0002", "NORD-0002-CN-01", "in_0002", cus(2), "sek", 10000, "void", now + 31)]
    return {
        "customers": _t("id name email metadata", "ssss", customers),
        "payment_intents": _t("id amount amount_received currency customer latest_charge status created", "siissssi", intents),
        "charges": _t("id amount currency customer payment_intent balance_transaction status amount_refunded created", "sisssssii", charges),
        "refunds": _t("id amount currency charge payment_intent balance_transaction status created", "sisssssi", refunds),
        "balance_transactions": _t("id amount fee net currency source type available_on", "siiisssi", balance),
        "payouts": _t("id amount currency balance_transaction status arrival_date", "sisssi", payouts),
        "invoices": _t("id number customer currency status subtotal total created", "sssssiii", invoices),
        "invoice_line_items": _t("id invoice amount currency quantity", "ssisi", items),
        "credit_notes": _t("id number invoice customer currency total status created", "sssssisi", credits),
    }


# ------------------------------------------------------------------------------------------------ Adyen
def _psp(i: int) -> str:
    return f"NRDL{i:06d}ADYN82"


def adyen() -> dict:
    """The standard webhook's items landed one row each, the amount in two columns (that landing is this demo's own choice),
    and the Settlement details report of one batch with the report's own column titles. The costs are invented."""
    rows = []

    def item(psp, original, merchant, event, day, ok, value, currency="EUR"):
        rows.append((psp, original, merchant, "NordlysetECOM", event, f"{DAY.format(day)}T10:00:00+01:00", ok, "visa", value, currency))
    for i in range(1, N + 1):
        value = 5000 * i
        item(_psp(i), None, str(1000 + i), "AUTHORISATION", i, "true", value)
        item(_psp(100 + i), _psp(i), str(1000 + i), "CAPTURE", i, "true", value)
    item(_psp(200), None, "1003", "AUTHORISATION", 3, "false", 15000)                       # planted: a refused payment, with its amount
    item(_psp(201), _psp(6), "1006", "REFUND", 20, "true", 10000)                           # planted: money back, stored positive
    item(_psp(202), _psp(7), "1007", "REFUND", 20, "true", 35000)                           # planted: a refund that failed later, with the same reference
    item(_psp(202), _psp(7), "1007", "REFUND_FAILED", 21, "true", 35000)
    item(_psp(203), _psp(8), "1008", "CHARGEBACK", 22, "true", 40000)
    item(_psp(204), None, "1013", "AUTHORISATION", 23, "true", 9000, "JPY")                 # planted: 9000 yen, not 90
    item(_psp(205), _psp(204), "1013", "CAPTURE", 23, "true", 9000, "JPY")
    batch = []

    def entry(kind, day, debit=None, credit=None, psp=None, modification=None, merchant=None, costs=(None,) * 4, currency="EUR"):
        """One row of the report: gross as given, net after the costs (added to a debit, taken off a credit)."""
        cost = sum((c for c in costs if c is not None), D(0))
        gross = (None, None) if kind in ("Fee", "MerchantPayout") else (debit, credit)
        batch.append(("NordlysetAB", "NordlysetECOM", psp, merchant, "visa" if psp else None, f"{DAY.format(day)} 21:00:00", "CET", kind, modification, currency, *gross,
                      D(1), currency, None if debit is None else debit + cost, None if credit is None else credit - cost, *costs, 71))
    for i in range(1, N + 1):                                          # the costs in one column, or in three for a rate split in its parts
        entry("Settled", i, credit=D(50 * i), psp=_psp(i), modification=_psp(100 + i), merchant=str(1000 + i),
              costs=(None, D("0.60"), D("1.80"), D("3.60")) if i == 12 else (D(i) / 2, None, None, None))
    entry("Refunded", 20, debit=D(100), psp=_psp(6), modification=_psp(201), merchant="1006")
    entry("Refunded", 20, debit=D(350), psp=_psp(7), modification=_psp(202), merchant="1007")
    entry("RefundFailed", 21, credit=D(350), psp=_psp(7), modification=_psp(202), merchant="1007")
    entry("Chargeback", 22, debit=D(400), psp=_psp(8), modification=_psp(203), merchant="1008", costs=(None, D(5), D(10), None))      # planted: a cost on top of the debit
    entry("Fee", 24, debit=D(12), modification="Transaction Fees November 2026")                                # planted: belongs to no payment
    entry("MerchantPayout", 25, debit=D(3334), modification="TX71000001XT batch 71, NordlysetECOM")               # planted: the payout is a row of its own batch
    entry("Settled", 23, credit=D(9000), psp=_psp(204), modification=_psp(205), merchant="1013", costs=(D(90), None, None, None), currency="JPY")
    entry("MerchantPayout", 25, debit=D(8910), modification="TX71000002XT batch 71, NordlysetECOM", currency="JPY")      # planted: a second currency in the same batch
    names = ("Company Account|Merchant Account|Psp Reference|Merchant Reference|Payment Method|Creation Date|TimeZone|Type|Modification Reference|Gross Currency|Gross Debit (GC)|"
             "Gross Credit (GC)|Exchange Rate|Net Currency|Net Debit (NC)|Net Credit (NC)|Commission (NC)|Markup (NC)|Scheme Fees (NC)|Interchange (NC)|Batch Number").split("|")
    kinds = ["string"] * 10 + ["decimal(18,2)"] * 3 + ["string"] + ["decimal(18,2)"] * 6 + ["bigint"]
    assert all(len(r) == len(names) == len(kinds) for r in batch)
    return {"notification_items": _t("pspReference originalReference merchantReference merchantAccountCode eventCode eventDate success paymentMethod amount_value amount_currency",
                                     "ssssssssis", rows),
            "settlement_details": (names, kinds, batch)}


# ------------------------------------------------------------------------------------------------ WooCommerce
def woo() -> dict:
    """wc_orders.customer_id is the WordPress user (0 for a guest); wc_customer_lookup has its own customer_id. The two number
    series overlap here, as they can in a shop: user 101 is customer 1, and user 1 (the shop's manager) is customer 101."""
    orders, items, stats, lookup = [], [], [], []
    customers = [(i, 100 + i, f"Person {i}", "Exempel", f"person{i}@shop.example", "SE") for i in range(1, N + 1)] + [(101, 1, "Shop", "Manager", "shop@shop.example", "SE"),
                                                                                                                  (102, None, "Guest", "Exempel", "guest@shop.example", "SE")]

    def order(oid, kind, status, user, customer, total, day, parent=0, paid=None, currency="EUR"):
        tax = total / 5
        orders.append((oid, status, currency, kind, tax, total, user, f"person{customer}@shop.example" if user else "guest@shop.example", f"{DAY.format(day)} 09:00:00", parent, paid))
        stats.append((oid, parent, f"{DAY.format(day)} 09:00:00", 2 if total > 0 else 0, total, tax, D(0), total - tax, status, customer))
        for k in (0, 1) if total > 0 else (0,):
            net = (total - tax) / (2 if total > 0 else 1)
            items.append((len(items) + 1, f"Desk {k + 1}", "line_item", oid))
            lookup.append((len(items), oid, 501 + (oid + k) % 5, 0, customer, 1 if total > 0 else 0, net, net))
    for i in range(1, N + 1):
        order(1000 + i, "shop_order", "wc-completed" if i % 2 else "wc-processing", 100 + i, i, D(50 * i), i, paid=_psp(i))
    order(1013, "shop_order", "wc-completed", 0, 102, D(75), 23, paid=_psp(204))
    order(1014, "shop_order", "wc-cancelled", 102, 2, D(900), 24)                          # planted: cancelled and failed orders keep their total
    order(1015, "shop_order", "wc-failed", 103, 3, D(150), 24)
    order(1016, "shop_order_refund", "wc-completed", 0, 6, D(-100), 25, parent=1006)       # a refund is its own row, negative
    return {
        "wp_wc_orders": _t("id status currency type tax_amount total_amount customer_id billing_email date_created_gmt parent_order_id transaction_id", "isssddissis", orders),
        "wp_woocommerce_order_items": _t("order_item_id order_item_name order_item_type order_id", "issi", items),
        "wp_wc_order_stats": _t("order_id parent_id date_created num_items_sold total_sales tax_total shipping_total net_total status customer_id", "iisiddddsi", stats),
        "wp_wc_order_product_lookup": _t("order_item_id order_id product_id variation_id customer_id product_qty product_net_revenue product_gross_revenue", "iiiiiidd", lookup),
        "wp_wc_customer_lookup": _t("customer_id user_id first_name last_name email country", "iissss", customers),
        "wp_wc_product_meta_lookup": _t("product_id sku global_unique_id", "iss", [(500 + i, f"DESK-{i:03d}" if i > 1 else "DESK-001-W", _gtin(21 + i if i > 1 else 21)) for i in range(1, 6)]),
    }


# ------------------------------------------------------------------------------------------------ Dolibarr
def dolibarr() -> dict:
    societe = [(i, n, f"CU2611-{i:05d}", "SU2611-00005" if i == 5 else None, 1, 1 if i == 5 else 0, _vat(2 + i), f"info@{n.split()[0].lower()}.example", f"www.{n.split()[0].lower()}.example", 1) for i, n in enumerate(NAMES, 1)]
    societe.append((13, "Omega Papper AB", None, "SU2611-00013", 0, 1, _vat(15), "info@omega.example", None, 1))
    products = [(i, f"DESK-{i:03d}", f"Desk {i}", _gtin(21 + i), D(100 * i), 1) for i in range(1, 6)]
    orders, order_lines, invoices, lines, pays, shares, links = [], [], [], [], [], [], []

    def invoice(rid, ref, kind, soc, ht, day, status, source=None, close=None):
        invoices.append((rid, ref, kind, soc, DAY.format(day), ht, ht * D("0.08"), ht * D("1.08"), status, close, source, "CHF", 1))
        for k in (1, 3):
            lines.append((len(lines) + 1, rid, 1 + (rid + k) % 5, k, ht * k / 4, ht * k / 4 * D("1.08")))
    for i in range(1, N + 1):
        ht = D(100 * i)
        orders.append((i, f"CO2611-{i:04d}", i, DAY.format(i), ht, ht * D("1.08"), 3, 1))
        order_lines += [(2 * i - 1, i, 1 + i % 5, 1, ht / 4), (2 * i, i, 1 + (i + 1) % 5, 3, ht * 3 / 4)]
        invoice(i, f"FA2611-{i:04d}", 0, i, ht, i, 2 if i <= 10 else 1)
        links.append((i, i, "commande", i, "facture"))
        if i <= 10:
            pays.append((i, f"PAY2611-{i:04d}", DAY.format(i), ht * D("1.08"), f"pi_doli{i:03d}:cus_doli{i:03d}@pk_live_demo", "StripeLive", 1))
            shares.append((i, i, i, ht * D("1.08")))
    invoice(13, "AV2611-0001", 2, 3, D(-150), 14, 2, source=3)                             # a credit note is stored negative
    invoice(14, "(PROV14)", 0, 4, D(5000), 15, 0)                                          # planted: a draft
    invoice(15, "FA2611-0013", 0, 6, D(2000), 16, 3, close="replaced")                     # planted: replaced by the next one
    invoice(16, "FA2611-0014", 1, 6, D(2100), 17, 1, source=15)
    invoice(17, "FA2611-0015", 4, 7, D(3000), 18, 1)                                       # planted: a pro forma invoice
    invoice(18, "AC2611-0001", 3, 8, D(500), 19, 2)                                        # a deposit: revenue or only a payment, by a setting
    return {
        "llx_societe": _t("rowid nom code_client code_fournisseur client fournisseur tva_intra email url entity", "isssiisssi", societe),
        "llx_product": _t("rowid ref label barcode price entity", "isssdi", products),
        "llx_commande": _t("rowid ref fk_soc date_commande total_ht total_ttc fk_statut entity", "isitddii", orders),
        "llx_commandedet": _t("rowid fk_commande fk_product qty total_ht", "iiiid", order_lines),
        "llx_facture": _t("rowid ref type fk_soc datef total_ht total_tva total_ttc fk_statut close_code fk_facture_source multicurrency_code entity", "isiitdddisisi", invoices),
        "llx_facturedet": _t("rowid fk_facture fk_product qty total_ht total_ttc", "iiiidd", lines),
        "llx_paiement": _t("rowid ref datep amount ext_payment_id ext_payment_site entity", "istdssi", pays),
        "llx_paiement_facture": _t("rowid fk_paiement fk_facture amount", "iiid", shares),
        "llx_element_element": _t("rowid fk_source sourcetype fk_target targettype", "iisis", links),
    }


BUILD = {"odoo": odoo, "stripe": stripe, "adyen": adyen, "woo": woo, "dolibarr": dolibarr}


# ------------------------------------------------------------------------------------------------ the answer key
# (schema, table, column, {the rows asked for}) -> the total, worked out from the story above: 1 + 2 + ... + 12 = 78.
ANSWER = (
    ("odoo", "account_move", "amount_untaxed", {"company_id": 1}, D(65500)),                 # 78,000 invoiced, 500 and 12,000 credited
    ("odoo", "account_move", "amount_total", {"company_id": 1}, D(81875)),
    ("odoo", "account_move", "amount_untaxed_signed", {"company_id": 1}, D(65500)),          # the signed column is not turned twice
    ("odoo", "account_move", "amount_untaxed", {"company_id": 2}, D(1000)),                  # the German company, in EUR
    ("odoo", "account_move_line", "price_subtotal", {"company_id": 1}, D(65500)),            # the lines say the same as their headers
    ("odoo", "sale_order", "amount_untaxed", {}, D(78000)),
    ("odoo", "sale_order_line", "price_subtotal", {}, D(78000)),
    ("odoo", "payment_transaction", "amount", {}, D(97500)),
    ("stripe", "payment_intents", "amount_received", {"currency": "sek"}, D(97500)),
    ("stripe", "payment_intents", "amount_received", {"currency": "jpy"}, D(30000)),         # yen have no decimals
    ("stripe", "charges", "amount", {"currency": "sek"}, D(97500)),
    ("stripe", "refunds", "amount", {}, D(1250)),
    ("stripe", "balance_transactions", "net", {}, D(96308)),                                 # what the bank line says: po_0001
    ("stripe", "balance_transactions", "fee", {}, D(1992)),
    ("stripe", "payouts", "amount", {}, D(96308)),
    ("stripe", "invoices", "total", {}, D(1875)),
    ("stripe", "credit_notes", "total", {}, D(125)),
    ("adyen", "notification_items", "amount_value", {"eventCode": "AUTHORISATION", "amount_currency": "EUR"}, D(3900)),
    ("adyen", "notification_items", "amount_value", {"eventCode": "AUTHORISATION", "amount_currency": "JPY"}, D(9000)),
    ("adyen", "notification_items", "amount_value", {"eventCode": "REFUND"}, D(450)),                      # 100, and 350 that failed later
    ("adyen", "notification_items", "amount_value", {"eventCode": "REFUND_FAILED"}, D(350)),
    ("adyen", "settlement_details", "Gross Credit (GC)", {"Gross Currency": "EUR"}, D(4250)),                    # 3,900 settled and 350 of a refund that failed
    ("adyen", "settlement_details", "Net Credit (NC)", {"Net Currency": "EUR"}, D(4211)),                        # less 39 in costs
    ("adyen", "settlement_details", "Net Debit (NC)", {"Net Currency": "EUR"}, D(877)),                          # 450 back, 415 for a chargeback and 12 in fees
    ("adyen", "settlement_details", "Net Credit (NC)", {"Net Currency": "JPY"}, D(8910)),
    ("adyen", "settlement_details", "Net Debit (NC)", {"Net Currency": "JPY"}, D(0)),
    ("woo", "wp_wc_orders", "total_amount", {}, D(3875)),                                    # 3,900 and a guest's 75, less 100 paid back
    ("woo", "wp_wc_order_stats", "net_total", {}, D(3100)),
    ("woo", "wp_wc_order_product_lookup", "product_net_revenue", {}, D(3100)),
    ("dolibarr", "llx_facture", "total_ht", {}, D(10250)),                                   # 7,800, less 150 credited, the replacement's 2,100 and the deposit's 500
    ("dolibarr", "llx_facture", "total_ht", {"type": 3}, D(500)),                            # the deposit alone: 9,750 where the setting says deposits are just payments
    ("dolibarr", "llx_facturedet", "total_ht", {}, D(10250)),
    ("dolibarr", "llx_paiement", "amount", {}, D(5940)),
)
# what the plain sum of the column gives instead: (schema, table, column, the wrong total, the planted reason)
TRAPS = (
    ("odoo", "account_move", "amount_untaxed", D(116400), "credit notes added, drafts, cancelled invoices, supplier bills, an entry and another currency in it"),
    ("odoo", "account_move_line", "balance", D(0), "both sides of every entry"),
    ("odoo", "payment_transaction", "amount", D(103750), "a failed payment"),
    ("stripe", "payment_intents", "amount_received", D(9780000), "the smallest unit, and two currencies"),
    ("stripe", "charges", "amount", D(10405000), "a failed charge, the smallest unit and two currencies"),
    ("stripe", "balance_transactions", "net", D(0), "the payout itself is one of the rows"),
    ("stripe", "invoices", "total", D(625000), "a void invoice and a draft, in the smallest unit"),
    ("stripe", "credit_notes", "total", D(22500), "a void credit note, in the smallest unit"),
    ("adyen", "notification_items", "amount_value", D(906000 - 8000 + 35000), "every event of a payment added, a refused one and yen in it"),
    ("adyen", "settlement_details", "Net Debit (NC)", D(13121), "the payouts themselves are rows, and two currencies"),
    ("woo", "wp_wc_orders", "total_amount", D(4925), "a cancelled and a failed order"),
    ("dolibarr", "llx_facture", "total_ht", D(20250), "a draft, a replaced invoice and a pro forma invoice"),
)


# Adyen's batch: {currency: the MerchantPayout row}, which is what the net credits less the net debits above must give
PAYOUTS = {"EUR": D(3334), "JPY": D(8910)}


def tables(schemas=SCHEMAS) -> dict:
    return {s: BUILD[s]() for s in schemas}


def sqlite(schemas=SCHEMAS):
    from . import multi_system_demo
    return multi_system_demo.sqlite(data=tables((schemas,) if isinstance(schemas, str) else schemas))
