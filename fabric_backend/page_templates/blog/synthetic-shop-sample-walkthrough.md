---
title: "A Walk Through the Synthetic Shop Sample: Seven Tables, Counted"
date: 2026-12-22
description: The shop sample on /check runs in your browser on synthetic tables. What the map, the counts and the findings show, one step at a time.
image: /static/blog/shop-sample-map.webp
image_alt: "The map of the synthetic shop sample: customers, orders, order_items, addresses, products, categories and audit_log, with the rule behind each key and link and one dashed suggestion between orders and addresses."
tags: Microsoft Fabric, Getting started, Synthetic data
---
# A Walk Through the Synthetic Shop Sample: Seven Tables, Counted

The quickest way to see what Krusgraph does is the shop sample on [/check](/check?example=sample). It is synthetic: seven
small tables of an invented shop. The engine runs in your browser, nothing is uploaded and no account is needed. This is
what you see, in order.

## The map

Seven tables: `customers`, `orders`, `order_items`, `addresses`, `products`, `categories` and `audit_log`. Each box
carries its key and the rule that found it:

- most tables are keyed by a column named like a key (rule K2),
- `order_items` is a line table, keyed by the order and the line number (rule K5),
- `audit_log` has no key (rule K3). No column is named like a key and none of its first columns is unique. A log is
  often like that, and that is fine: it can point at other tables, but nothing can point at it.

Each link carries its rule too. Here they are all R1: a column named after another table, such as `orders.customer_id`
to `customers`.

## The counts

Above the map, the result says what was counted on the rows: all six keys and all six relationships of the plan, each
over the whole table of the sample. In the sample, 6 of 6 keys are unique and 6 of 6 relationships hold without orphans,
that is, with no reference that has no matching row.

![The result of the check on the shop sample: 6 of 6 keys unique, and 2 000 against 1 000 for an order amount summed over its order lines.](/static/blog/shop-sample-total-doubles.webp)

## The findings

Counts that hold do not mean nothing is wrong. The findings and suggestions include:

- **The total that doubles.** Shown on two extra synthetic tables: an order of 1 000 with two lines comes out as 2 000 when the order amount is summed over
  the joined lines. The fix: sum the order amount on the orders table, or sum the line amounts. Never the order amount
  over its lines. The longer version is in [Why your Fabric totals double](/blog/fabric-totals-double-after-join).
- **A price summed once per order line.** The same trap for `products.list_price` over `order_items`.
- **`audit_log` has no key.** A question for you: does it have one?
- **A suggestion to decide on.** `orders.ship_to_id` is in no relationship by name, but every value is found in
  `addresses`. The check proposes the link and leaves it to you: accept it as a confirmed relationship, or skip it.
  Accepting is your decision, not a fact the data proved.

Every finding comes with the SQL that counted it, so you can run it yourself.

## What the same plan gives

From the plan and your decisions, the page offers drafts made in your browser: a Power BI model and a simple report
preview, a Fabric IQ ontology file, a starter for an app, and an evidence report for a hand-over. They are drafts to
review; in your own Fabric, the same plan is what Krusgraph builds from, after a dry run and your yes.

To do the same on your own tables, see [Three ways into Krusgraph](/blog/three-ways-in).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
