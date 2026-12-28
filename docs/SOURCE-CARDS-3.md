# Source cards 3: Odoo, Stripe, Adyen, WooCommerce and Dolibarr

*Written 28 December 2026, round SYS5.*

Five source cards in `fabric_backend/sources/cards3/` and four small knowledge packs, read only with the operator switch
`KRUSGRAPH_SOURCE_CARDS3=1` (off by default; off, every answer is the same as before). One page per system:
[Odoo](systems/ODOO.md), [Stripe](systems/STRIPE.md), [Adyen](systems/ADYEN.md),
[WooCommerce](systems/WOOCOMMERCE.md) and [Dolibarr](systems/DOLIBARR.md). Krusgraph is not affiliated with any of
their vendors, calls none of these systems and creates no connection. A card or pack is not a connector.

## What the switch turns on

| Part | What it does | Needs also |
|---|---|---|
| Source cards | `ingest_plan_draft` knows the five by name: objects, keys, the way into Fabric, traps and questions | `KRUSGRAPH_INGEST_PLAN` for the tool |
| Knowledge packs `odoo`, `stripe`, `woocommerce`, `dolibarr` | keys, links, table roles and personal columns in the plan ([PACKS.md](PACKS.md)) | – |
| Suggested sums | the rules below, in the semantic model over the source tables and over gold | – |
| Document links | a payment tied to the sale by the provider's reference, rule D1 ([MULTI-SOURCE.md](MULTI-SOURCE.md)) | tables of two systems in one plan |
| Masters | customers and products across systems, rules M1 to M6 ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)) | `KRUSGRAPH_CARD_MASTERS`, `KRUSGRAPH_CONCEPT_MASTERS` |

Adyen has a card and no pack: one table was read. The packs exist because the general name rules find **no** link in any of
the five invented sets: every key is called `id` or `rowid`.

## The rules for the sums

- **Sign.** A credit note stored positive is turned (Odoo's `amount_untaxed` and `amount_total`). One stored negative is not
  (Odoo's `_signed` columns, Dolibarr, WooCommerce's refunds).
- **Status.** Drafts, cancelled and void documents, failed payments and refused authorisations are left out.
- **Kind.** Supplier bills, plain journal entries and pro forma invoices are not revenue.
- **Deposits.** In Dolibarr the setting `FACTURE_DEPOSITS_ARE_JUST_PAYMENTS` decides whether a deposit invoice (`type` 3) is
  revenue. The card asks. The suggested sum counts deposits, as Dolibarr does with the setting off, and its `why` says so. The
  answer key has both: 10,250 with the deposit, 9,750 where it is only a payment.
- **Smallest unit.** Stripe's and Adyen's amounts are divided by what the row's currency has: 100 for most, 1 for JPY, 1,000
  for KWD. The exceptions come from Odoo 19.0's source; the providers' own lists were not read.
- **One unit.** A total is given only where the rows share one currency or, for amounts in the company's currency, one company.
- **Payout.** The payout's own row is left out of the balance transactions, so `net` is what the bank receives.
- **No codes.** Statuses, ranks and references are never offered as a sum.

Two smaller rules come with the packs. A line's link to its own document is the active one in the semantic model, before a
customer they share. And a table is a fact or a dimension as the pack says, since in Odoo everything points at the contacts.

## The invented set

`fabric_backend/card3_demos.py` has the rows, the answer key and what a plain sum gives instead. The names are invented, such
as Alpha AB. The tests plan it, count every key and link in SQLite, read the drafted sums with a small DAX reader of their own
and compare them with the answer key, over the source tables and over the drafted gold views
(`tests/test_sys5_totals.py`, `tests/test_sys5_source_cards.py`). Power BI has not read these sums.

| System | Keys | Links | Orphans | Totals compared |
|---|---|---|---|---|
| Odoo | 13 of 13 unique | 25 | 0 | 8 |
| Stripe | 9 of 9 unique | 11 | 0 | 9 |
| Adyen | none proposed | – | – | 3 |
| WooCommerce | 6 of 6 unique | 9 | 0 | 3 |
| Dolibarr | 9 of 9 unique | 9 | 0 | 4 |

Across them, three document links hold and are offered to a person: Odoo's payment to Stripe's payment intent, WooCommerce's
order to Adyen's payment, and Adyen's merchant reference to WooCommerce's order. Odoo and Dolibarr share 12 of 13 customers by
VAT number, since one has `/` for its number, so that link is a finding and is not offered.

## Looked at and left out

| System | Why there is no card |
|---|---|
| Klarna | its documentation was refused from the session, and no server library of its own was found on npm or PyPI |
| DATEV | not read in this round |
| IFS Cloud | its documentation is published per installation; no public source was read |

Nothing here has been run against such a system or in Fabric: [LIVE-TEST.md](LIVE-TEST.md).
