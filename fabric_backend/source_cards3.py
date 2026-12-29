"""SYS5 (28 December 2026): five more systems, behind the operator switch KRUSGRAPH_SOURCE_CARDS3 (off by default: every
answer stays as before, byte for byte): Odoo, Stripe, Adyen, WooCommerce and Dolibarr (docs/SOURCE-CARDS-3.md).

What the switch turns on:

1. The source cards in fabric_backend/sources/cards3/, read by ingest_plan.cards() with the others.
2. Four knowledge packs in gated_packs/ (odoo, stripe, woocommerce, dolibarr): keys and links the name rules cannot find,
   since a reference is called partner_id where the table is res_partner, or fk_soc where it is llx_societe. Adyen has no
   pack: its webhook and its settlement report are two tables whose rows are events and entries, not masters and documents.
3. With KRUSGRAPH_CARD_MASTERS and KRUSGRAPH_CONCEPT_MASTERS also on, the cards' customer and product masters, two more
   names for rule M1 (EXTRA_IDENTIFIERS) and a card's `gtin_columns` as GTINs (Odoo's and Dolibarr's `barcode`): a value whose
   check digit fails still matches nothing.
4. Document headers and reference fields for document_links (D0, D1): an order, an invoice and the payment provider's own
   id, so a payment in Odoo is matched with a Stripe payment intent or an Adyen PSP reference, and an Adyen payment with
   the order whose number is its merchantReference. Counted on the rows and accepted by a person, as every D1.
5. The model's suggested sums over these tables (card_measures): credit notes, drafts, amounts in the smallest currency
   unit and money that is not revenue (docs/SOURCE-CARDS-3.md lists each rule and what it was read from).

PAYDOC1 (29 December 2026): Stripe's and Adyen's facts read again in their own documentation, and Adyen's Settlement details
report added: the net credits of a batch less its net debits are the payout.

Nothing here calls a system or Fabric. Tested on card3_demos.py's invented rows; not run in Fabric.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

FLAG = "KRUSGRAPH_SOURCE_CARDS3"
_ON = {"1", "true", "yes", "on"}
DIR = Path(__file__).with_name("sources") / "cards3"
PACKS = Path(__file__).with_name("gated_packs")
PACK_NAMES = ("dolibarr", "odoo", "stripe", "woocommerce")
EXTRA_IDENTIFIERS = {"organisation number": ("companyregistry", "bronnoysundnumber"), "vat id": ("tvaintra",)}

# document_links: the headers and the number another system writes. A payment provider's row has kind "payment": only a
# reference field made for a provider's id points at it.
_ODOO = {"system": "odoo", "name": "Odoo", "words": ("odoo",), "kind": "erp"}
_DOLI = {"system": "dolibarr", "name": "Dolibarr", "words": ("dolibarr",), "kind": "erp"}
DOCUMENTS = (
    {**_ODOO, "table": "sale_order", "key": ("id",), "number": "name", "company": "company_id", "concept": "order"},
    {**_ODOO, "table": "account_move", "key": ("id",), "number": "name", "company": "company_id", "concept": "invoice"},
    {**_ODOO, "table": "payment_transaction", "key": ("id",), "number": "reference", "concept": "payment"},
    {"system": "stripe", "name": "Stripe", "words": ("stripe",), "kind": "payment", "table": "payment_intents", "key": ("id",), "number": "id", "concept": "payment"},
    {"system": "adyen", "name": "Adyen", "words": ("adyen",), "kind": "payment", "table": "notification_items", "key": ("pspReference", "eventCode"), "number": "pspReference", "concept": "payment",
     "rows": ("eventCode", "AUTHORISATION")},          # one row per payment: a refund and its failure share a pspReference
    *({"system": "woocommerce", "name": "WooCommerce", "words": ("woo", "woocommerce"), "kind": "erp", "table": t, "key": ("id",), "number": "id",
       "concept": "order", "require": ("parent_order_id",)} for t in ("wp_wc_orders", "wc_orders")),
    {**_DOLI, "table": "llx_commande", "key": ("rowid",), "number": "ref", "company": "entity", "concept": "order"},
    {**_DOLI, "table": "llx_facture", "key": ("rowid",), "number": "ref", "company": "entity", "concept": "invoice"},
)
REFERENCE_FIELDS = (
    {"system": "odoo", "table": "payment_transaction", "column": "provider_reference", "to": ("payment", ("payment",)), "norm": "ID"},
    {"system": "adyen", "table": "notification_items", "column": "merchantReference", "to": ("erp", ("order", "invoice"))},
    *({"system": "woocommerce", "table": t, "column": "transaction_id", "to": ("payment", ("payment",)), "norm": "ID"} for t in ("wp_wc_orders", "wc_orders")),
)

# How many decimals an amount in the smallest unit has. NOT_TWO is ISO 4217's, as Odoo 19.0's source lists it; PROVIDER is
# where the provider's own page says otherwise, read on 29 December 2026: https://docs.stripe.com/currencies and
# https://docs.adyen.com/development-resources/currency-codes. Adyen's page names every currency below but BIF, CLF, UYI and
# UYW. Stripe's names no currency with three or four decimals, so those are ISO 4217's here.
NOT_TWO = {"BHD": 3, "BIF": 0, "CLF": 4, "CLP": 0, "DJF": 0, "GNF": 0, "IQD": 3, "ISK": 0, "JOD": 3, "JPY": 0, "KMF": 0, "KRW": 0, "KWD": 3, "LYD": 3,
           "OMR": 3, "PYG": 0, "RWF": 0, "TND": 3, "UGX": 0, "UYI": 0, "UYW": 4, "VND": 0, "VUV": 0, "XAF": 0, "XOF": 0, "XPF": 0}
PROVIDER = {"stripe": {"ISK": 2, "UGX": 2, "MGA": 0}, "adyen": {"CLP": 2, "CVE": 0, "IDR": 0, "ISK": 2}}


def on(environ=None) -> bool:
    """KRUSGRAPH_SOURCE_CARDS3: Odoo, Stripe, Adyen, WooCommerce and Dolibarr. Read at each call."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


@lru_cache(maxsize=1)
def _load() -> dict[str, dict]:
    out = {}
    for p in sorted(DIR.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["card"]] = {**data, "card_path": f"sources/cards3/{p.name}"}
    return out


def cards(environ=None) -> dict[str, dict]:
    """{card id: card} of sources/cards3/ with the switch on (a copy); {} with it off."""
    return json.loads(json.dumps(_load())) if on(environ) else {}


def packs(environ=None) -> dict[str, Path]:
    """{pack: directory} of the four packs; empty with the switch off."""
    return {p: PACKS / p for p in PACK_NAMES} if on(environ) else {}


def identifiers(base: dict, environ=None) -> dict:
    """cross_match's identifier names with EXTRA_IDENTIFIERS added to their kinds; as they are with the switch off."""
    if not on(environ):
        return base
    return {k: v + tuple(x for x in EXTRA_IDENTIFIERS.get(k, ()) if x not in v) for k, v in base.items()}


def extend_documents(documents: tuple, environ=None) -> tuple:
    return documents + DOCUMENTS if on(environ) else documents


def reference_fields(fields: tuple, environ=None) -> tuple:
    return fields + REFERENCE_FIELDS if on(environ) else fields


def decimals(provider: str, currency) -> int:
    """The decimals of an amount a provider gives in the smallest unit of `currency`."""
    c = str(currency or "").strip().upper()
    return PROVIDER.get(provider, {}).get(c, NOT_TWO.get(c, 2))


_ROLE = {"header": "fact", "item": "fact", "master": "dimension", "organization": "dimension"}


def pack_roles(plan, roles: dict, share: dict) -> dict:
    """graphs.roles with what one of the four packs says a table is: a document or its lines a fact, a master a dimension. In
    Odoo everything points at res_partner and a line is pointed at by the order's link to the invoice, so the counts alone
    read the contacts as a fact and the invoice lines as a bridge. As they are with the switch off, and for every other table."""
    if not on():
        return roles
    from .sap_pack import load
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    levels = {n: t["level"] for p in PACK_NAMES for n, t in load(p)["tables"].items()}
    out = dict(roles)
    for t, name in known.items():
        role = _ROLE.get(levels.get(name))
        if t in out and role and out[t]["role"] not in (role, "isolated") and (role == "dimension" or share.get(t)):
            out[t] = {"role": role, "why": f"the pack says {name} is a {'document or its lines' if role == 'fact' else 'master'}; " + out[t]["why"]}
    return out


def link_shapes(plan) -> dict[int, int]:
    """id() of a link by one of the four packs -> its rank among the links that can be active (graphs.SHAPES): 3 from a line to
    its own document, -1 out of a table that only ties two documents together. Their lines have a key of their own, so the
    counted rule does not see an item and its header in the link's columns: a shared customer took the active path, and the
    invoice's lines could not read what kind of document they are on. Empty with the switch off."""
    if not on():
        return {}
    from .sap_pack import load
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    level = {n: t["level"] for p in PACK_NAMES for n, t in load(p)["tables"].items()}
    links = {(r["source"], r["target"]) for p in PACK_NAMES for r in load(p)["relationships"]}
    out = {}
    for r in plan.relationships:
        a, b = known.get(r.source), known.get(r.target)
        if (a, b) in links:
            if level.get(a) == "document_flow":
                out[id(r)] = -1
            elif level.get(a) == "item" and level.get(b) == "header":
                out[id(r)] = 3
    return out


# ------------------------------------------------------------------------------------------------ the suggested sums
def _bare(name: str) -> str:
    """The table's own name: the last part of a dotted one, without WordPress's prefix before WooCommerce's tables."""
    n = name.rsplit(".", 1)[-1].lower()
    at = n.find("wc_")
    return n[at:] if at > 0 and n[at:] in ("wc_orders", "wc_order_stats", "wc_order_product_lookup") else n


# table -> (columns that must be there, {amount columns: rule name}, columns never summed)
_TABLES = {
    "account_move": ("move_type state company_id", {"amount_untaxed amount_tax amount_total amount_residual": "move",
                     "amount_untaxed_signed amount_total_signed amount_residual_signed amount_untaxed_in_currency_signed amount_total_in_currency_signed": "move_signed"}, ""),
    "account_move_line": ("move_id display_type parent_state", {"price_subtotal price_total quantity": "move_line", "debit credit balance amount_currency amount_residual": "ledger"}, ""),
    "sale_order": ("state client_order_ref invoice_status", {"amount_untaxed amount_tax amount_total": "order"}, "currency_rate"),
    "sale_order_line": ("order_id display_type", {"price_subtotal price_total price_tax product_uom_qty": "order_line"}, "price_unit"),
    "payment_transaction": ("provider_reference state", {"amount": "transaction"}, ""),
    "account_payment": ("payment_type partner_id", {"amount": "payment"}, ""),
    "res_partner": ("commercial_partner_id customer_rank", {}, "customer_rank supplier_rank is_company active employee"),
    "product_template": ("list_price default_code", {}, "active list_price"),
    "product_product": ("product_tmpl_id default_code", {}, "active"),
    "account_account": ("account_type", {}, "active"),
    "res_currency": ("rounding decimal_places", {}, "rounding decimal_places"),
    "payment_intents": ("latest_charge currency status", {"amount": "stripe_paid", "amount_received": "stripe"}, "created"),
    "charges": ("payment_intent balance_transaction currency status", {"amount amount_captured amount_refunded": "stripe_paid"}, "created"),
    "refunds": ("charge balance_transaction currency status", {"amount": "stripe_paid"}, "created"),
    "balance_transactions": ("fee net currency type", {"amount net": "stripe_balance", "fee": "stripe"}, "created available_on exchange_rate"),
    "payouts": ("arrival_date balance_transaction currency status", {"amount": "stripe_payout"}, "created arrival_date"),
    "transfers": ("date currency", {"amount": "stripe_transfer"}, "created date"),
    "credit_notes": ("invoice currency status", {"total amount subtotal": "stripe_credit"}, "created"),
    "invoices": ("number customer currency status", {"subtotal total amount_due amount_paid amount_remaining": "stripe_invoice"}, "created"),
    "invoice_line_items": ("invoice currency", {"amount subtotal": "stripe_invoice_line"}, ""),
    "notification_items": ("pspreference eventcode success amount_currency", {"amount_value": "adyen"}, ""),
    "settlement_details": ("type net_currency net_debit_nc net_credit_nc batch_number", {"net_debit_nc net_credit_nc commission_nc markup_nc scheme_fees_nc interchange_nc": "adyen_net",
                           "gross_debit_gc gross_credit_gc": "adyen_gross"}, "batch_number exchange_rate"),
    "wc_orders": ("parent_order_id type status", {"total_amount tax_amount": "woo"}, ""),
    "wc_order_stats": ("net_total status", {"total_sales net_total tax_total shipping_total num_items_sold": "woo"}, ""),
    "wc_order_product_lookup": ("product_net_revenue order_id", {"product_net_revenue product_gross_revenue product_qty": "woo_line"}, ""),
    "llx_facture": ("type fk_statut close_code", {"total_ht total_tva total_ttc": "doli"}, "type fk_statut entity"),
    "llx_facturedet": ("fk_facture", {"total_ht total_tva total_ttc qty": "doli_line"}, ""),
    "llx_commande": ("fk_statut fk_soc", {"total_ht total_tva total_ttc": "doli_order"}, "fk_statut entity"),
    "llx_paiement": ("ext_payment_id datep", {"amount": "doli_payment"}, "entity"),
    "llx_paiement_facture": ("fk_paiement fk_facture", {"amount": "doli_share"}, ""),
    "llx_societe": ("code_client fournisseur", {}, "client fournisseur entity"),
    "llx_product": ("ref label", {}, "entity"),
    "llx_commandedet": ("fk_commande", {"total_ht total_tva total_ttc qty": "doli_order_line"}, ""),
}
_STRIPE_ONLY = {"charges", "refunds", "payouts", "transfers", "credit_notes", "invoices", "invoice_line_items"}      # ordinary words: only beside a table of Stripe's own
_STRIPE_OWN = {"payment_intents", "balance_transactions"}
_STRIPE_REFERENCES = ("payment_intent", "balance_transaction", "latest_charge", "charge", "invoice", "customer")       # FIX7: Stripe's data export ends them in _id
_UNIT = "the amount is in the smallest currency unit, so it is divided by the currency's own factor"


def _plain(column: str) -> str:
    """A column title as a name: Net Credit (NC), or Net_Credit__NC_ after a load that replaces what a name cannot have, is net_credit_nc."""
    return re.sub(r"[^a-z0-9]+", "_", column.lower()).strip("_")


def _switch(ref: str, values: dict, other) -> str:
    q = lambda v: f'"{v}"' if isinstance(v, str) else str(v)                                 # noqa: E731
    return f"SWITCH({ref}, " + ", ".join(f"{q(k)}, {v}" for k, v in values.items()) + f", {other})"


def _factor(provider: str, ref: str) -> str:
    """The divisor of an amount in the smallest unit: 100, and the exceptions by currency."""
    every = {c: decimals(provider, c) for c in sorted({*NOT_TWO, *PROVIDER[provider]})}
    return _switch(f"UPPER({ref})", {c: 10 ** n for c, n in every.items() if n != 2}, 100)


def _rule(name: str, own, header):
    """(weights, divisor, [guard columns], why) of a rule. `own(column)` is a column of the row, `header(table, column)` one of
    its document, None when it is not reached."""
    move = {"out_invoice": 1, "out_receipt": 1, "out_refund": -1}
    posted = lambda r: f'IF({r} = "posted", 1, 0)'                                            # noqa: E731
    if name == "move":
        return [_switch(own("move_type"), move, 0), posted(own("state"))], None, ["currency_id"], \
            "account_move holds supplier bills and plain entries too, and stores a credit note positive: only posted customer documents count, credit notes minus"
    if name == "move_signed":
        return [_switch(own("move_type"), {k: 1 for k in move}, 0), posted(own("state"))], None, ["company_id"], \
            "only posted customer documents count; Odoo already stores a credit note negative here, in the company's own currency"
    if name == "move_line":
        ref = header("account_move", "move_type")
        return ref and ([_switch(ref, move, 0), posted(own("parent_state")), f'IF({own("display_type")} = "product", 1, 0)'], None, ["currency_id"],
                        "the entry's tax and receivable lines are rows too: only the product lines of posted customer documents count, credit notes minus")
    if name == "ledger":
        return [posted(own("parent_state"))], None, ["company_id"], "only posted entries count; debit and credit of one entry are equal, so split it by account"
    if name in ("order", "order_line"):
        ref = own("state") if name == "order" else header("sale_order", "state")
        return ref and ([f'IF({ref} = "sale", 1, 0)'], None, ["currency_id"], "quotations and cancelled orders are rows too: only confirmed orders count")
    if name == "transaction":
        return [f'IF({own("state")} = "done", 1, 0)'], None, ["currency_id"], "an attempt that failed keeps its amount: only confirmed transactions count"
    if name == "payment":
        return [_switch(own("payment_type"), {"inbound": 1, "outbound": -1}, 0)], None, ["currency_id"], "the amount has no sign: money out counts as minus"
    if name.startswith("stripe"):
        w, why = {"stripe": ([], ""),
                  "stripe_paid": ([lambda: f'IF({own("status")} = "succeeded", 1, 0)'], "; an attempt that did not succeed keeps its amount and is left out"),
                  "stripe_balance": ([lambda: _switch(own("type"), {"payout": 0, "payout_cancel": 0, "payout_failure": 0}, 1)],
                                     "; the payouts themselves are left out, so the net is what the payouts are made of, after fees and refunds"),
                  "stripe_payout": ([lambda: _switch(own("status"), {"failed": 0, "canceled": 0}, 1)], "; a failed or cancelled payout is left out. A payout is net of fees and refunds: no revenue"),
                  "stripe_transfer": ([lambda: _switch(own("status"), {"failed": 0, "canceled": 0}, 1)] if own("status") else [],
                                      "; the export has the payouts here, net of fees and refunds: no revenue. A platform's transfers to connected accounts are rows here too"),
                  "stripe_credit": ([lambda: f'IF({own("status")} = "issued", 1, 0)'], "; a void credit note is left out. The amount is positive: take it from the invoices"),
                  "stripe_invoice": ([lambda: _switch(own("status"), {"draft": 0, "void": 0}, 1)], "; drafts and void invoices are left out. Credit notes are in credit_notes"),
                  "stripe_invoice_line": ([lambda: (r := header("invoices", "status")) and _switch(r, {"draft": 0, "void": 0}, 1)], "; the lines of drafts and void invoices are left out")}[name]
        weights = [f() for f in w]
        return None if None in weights else (weights, _factor("stripe", own("currency")), ["currency"], _UNIT + why)
    if name == "adyen":
        ok = own("success")
        return [f'IF({ok} = {"TRUE()" if own.kind("success") == "boolean" else chr(34) + "true" + chr(34)}, 1, 0)'], _factor("adyen", own("amount_currency")), \
            ["amount_currency", "eventCode"], _UNIT + "; an authorisation, its capture and its refund are three rows with positive amounts, so there is a value only for one eventCode; an event that did not succeed is left out"
    if name in ("adyen_net", "adyen_gross"):
        return [_switch(own("type"), {"MerchantPayout": 0}, 1)], None, ["net_currency" if name == "adyen_net" else "gross_currency"], \
            "the report's amounts have decimals and are not divided; the payout's own row is left out" + (
                ", so net credits less net debits are the payout; the fees are already in the net amounts" if name == "adyen_net" else "")
    if name.startswith("woo"):
        ref = own("status") if name == "woo" else header("wc_orders", "status")
        gone = {s: 0 for s in ("wc-pending", "wc-failed", "wc-cancelled", "wc-checkout-draft", "auto-draft", "trash")}
        return ref and ([_switch(ref, gone, 1)], None, ["currency"] if own("currency") else [], "orders that are unpaid, failed, cancelled or drafts keep their total and are left out; a refund is a row of its own, already negative")
    if name in ("doli", "doli_line"):
        at = own if name == "doli" else (lambda c: header("llx_facture", c))
        refs = [at("fk_statut"), at("type"), at("close_code")]
        return None if None in refs else ([_switch(refs[0], {0: 0}, 1), _switch(refs[1], {4: 0}, 1), f'IF({refs[2]} = "replaced", 0, 1)'], None, ["entity" if name == "doli" else ("llx_facture", "entity")],
                                          "drafts, pro forma invoices and invoices replaced by another are rows too and are left out; a credit note is already negative; deposit invoices "
                                          "(type 3) are counted as revenue, as Dolibarr does until FACTURE_DEPOSITS_ARE_JUST_PAYMENTS is on: that setting decides, so ask, and leave type 3 out where it is on")
    if name == "doli_payment":
        return [], None, ["entity"], "one payment can cover several invoices: the share per invoice is in llx_paiement_facture"
    if name == "doli_share":
        return [], None, [("llx_facture", "entity")], "the part of a payment that went to one invoice"
    ref = own("fk_statut") if name == "doli_order" else header("llx_commande", "fk_statut")
    return ref and ([f"IF({ref} > 0, 1, 0)"], None, ["entity" if name == "doli_order" else ("llx_commande", "entity")], "drafts and cancelled orders are rows too and are left out")


def card_measures(plan, chosen, measures: list[dict], active) -> list[dict]:
    """The model's suggested sums over the five systems' tables, by the rules above: each row gets its weight and an amount in
    the smallest unit its divisor, and where the rows can hold several currencies or companies the measure has a value only for
    one. A sum whose rule needs a column that is not reached is left out. The measures as they are with the switch off."""
    if not on():
        return measures
    from .gold_totals import _reach
    from .level_measures import _dax_col, _dax_table, _guarded
    from .semantic_model import data_type, number_format
    here: dict[tuple, dict] = {}
    for t in chosen:
        here.setdefault((t.name.rpartition(".")[0], _bare(t.name)), t)
    known = {}
    for (part, bare), t in here.items():
        spec, titled = _TABLES.get(bare), bare == "settlement_details"            # a report's file has titles, not names
        cols = {_plain(c) if titled else c.lower(): c for c in t.column_names}
        if bare in _STRIPE_ONLY | _STRIPE_OWN:
            cols = {**{r: cols[f"{r}_id"] for r in _STRIPE_REFERENCES if f"{r}_id" in cols}, **cols}
        if spec and all(c in cols for c in spec[0].split()) and (
                bare not in _STRIPE_ONLY or any((part, own) in here for own in _STRIPE_OWN)):
            known[t.name] = (part, spec, cols)
    carried_codes = {f"{t.rsplit('.', 1)[-1]}_{c}".lower() for t, (_, spec, _c) in known.items() for c in spec[2].split()}
    out, names = [], {m["name"].lower() for m in measures}
    for m in measures:
        c = m.get("column")
        if m["table"] not in known or not c:
            out.append(m)
            continue
        table = m["table"]
        part, (_, amounts, never), cols = known[table]
        said = next((k for k, v in cols.items() if v == c), c.lower())
        if said in never.split() or c.lower() in carried_codes or re.search(r"(^|_)fk_[a-z_]+$", c.lower()):
            continue
        rule = next((r for names, r in amounts.items() if said in names.split()), None)
        plain, dt = f"SUM({_dax_col(table, c)})", _dax_table(table)
        if rule and "SUMX(VALUES(" in m["expression"] and "MAX(" in m["expression"]:        # "once per": the pack knows the column is the row's own amount
            m = {**m, "name": f"Total {c}" if f"Total {c}".lower() not in names else f"Total {c} ({table})", "expression": plain,
                 "why": f"{table}.{c} is the row's own amount, so every row counts, also where two rows of one document are equal"}
        if rule is None or plain not in m["expression"]:
            out.append(m)
            continue

        def own(name: str, table=table, cols=cols):
            return _dax_col(table, cols[name.lower()]) if name.lower() in cols else None
        own.kind = lambda name, table=table, cols=cols: data_type(next(x.data_type for x in plan.schema[table].columns if x.name == cols[name.lower()]) or "unknown")

        def header(bare: str, name: str, table=table, part=part):
            t = here.get((part, bare))
            got = next((x for x in t.column_names if x.lower() == name), None) if t is not None else None
            carried = f"{t.name.rsplit('.', 1)[-1]}_{name}".lower() if t is not None else None       # a gold line view carries its document's columns
            return (_reach(table, t.name, got, active) if got else None) or (_dax_col(table, cols[carried]) if carried in cols else None)
        got = _rule(rule, own, header)
        if not got:
            continue
        weights, divisor, guards, why = got
        value = f"{_dax_col(table, c)}" + (f" / {divisor}" if divisor else "")
        total = f"SUMX({dt}, {' * '.join([value, *weights])})"
        new = total if guards else m["expression"].replace(plain, total)      # the rule says which unit the amount is in: no other currency of the row
        need = []
        for g in guards:
            t = here.get((part, g[0])) if isinstance(g, tuple) else plan.schema[table]
            if isinstance(g, tuple) and t is not None and (carried := f"{t.name.rsplit('.', 1)[-1]}_{g[1]}".lower()) in cols:
                t, g = plan.schema[table], carried                                             # on gold the line carries it
            got = next((x for x in t.column_names if x.lower() == (g[1] if isinstance(g, tuple) else g).lower()), None) if t is not None else None
            got = got or (cols.get(g) if isinstance(g, str) and t is plan.schema[table] else None)
            if got and f"HASONEVALUE({_dax_col(t.name, got)})" not in new:
                need.append((t.name, got))
        out.append({**m, "expression": _guarded(new, need), **({"format": number_format("decimal")} if divisor else {}), "why": f"{m['why']}; {why}"
                    + (f"; a value only where the rows share one {' and one '.join(g for _, g in need)}" if need else "")})
    return out
