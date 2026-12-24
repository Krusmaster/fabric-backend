---
title: How Krusgraph Infers Keys and Relationships by Rules
date: 2026-12-22
description: "With no declared keys in a lakehouse, Krusgraph proposes them by named rules: K0 to K6 for keys, R0 to R6 for links, and nothing ambiguous is guessed."
image: /static/blog/inference-rules-table.webp
image_alt: The rules table on the docs page How relationships are inferred, with the key rules K0 to K5 and what each one means.
tags: Microsoft Fabric, Lakehouse, Data modelling, Rules
---
# How Krusgraph Infers Keys and Relationships by Rules

A lakehouse has no declared keys, so names are most of what there is. Krusgraph reads the tables' column names and
types and proposes a key for each table and the relationships between them. Every result says which rule produced it,
so you can see why and overrule it.

## Declared keys first

Declared primary and foreign keys, which a warehouse can have, always win: they are rules K0 and R0. Keys you pass
yourself are K1. The other rules only fill in what nothing declared.

## Keys from names

- **K2** takes a column named like a key: `id`, `<table>_id`, `<singular>_id`, `<table>_key`, `<table>_code`, `_no`,
  `_nr` and a few more, or an abbreviation of the table name with one of those suffixes.
- **K4** is a junction table: no column names a key and the table starts with two or more reference columns, which
  together are the key.
- **K5** is a line table: the reference to the header plus a line-number column (`order_items`: the order and the
  line).
- **K3** says what happens when nothing matches: the table gets no key. It can still be listed, but nothing can point
  at it, and the plan says so.

## Relationships from names

- **R1** links a column named `<other table>_id` (or `_key`, `_code`, `_no`) to that table's key.
- **R2** links a column with exactly the same name as another table's single key column, as long as the name is not just
  `id`.
- **R3** links a table that holds all the columns of another table's composite key.
- **R4** is the weakest name match: a synonym from a small documented table (abbreviations, Swedish and German business
  words), a role before the table's name (`ShipToAddressID` to `Address`) or an abbreviation. It is always marked on the
  relationship, so a translated name is never hidden.

## Rules that read the rows

Some answers are not in the names. When Krusgraph may read the rows:

- **K6** finds a key in the data: a column that is unique and never empty and named like an identifier, or the shortest
  unique combination of the first columns. A client column that leads the table is part of the key, and so is a company
  column that leads the table and repeats in the rows.
- **R5** links a code column to a table keyed by that code, only when every value of the column is in the other table's
  key and exactly one table qualifies.
- **R6** settles some columns the names left ambiguous, counted in the rows.

## What is never guessed

A column that could point at two tables is reported, never guessed. A column no rule matches is left unlinked, and you
can confirm a link yourself. And a proposal is not yet a fact: each key and link is then counted on the rows for
duplicates, empty values and references with no matching row, and what the counts leave open is for a person to decide.

The rules in the engine's own words are on [How relationships are inferred](/docs/concepts/how-relationships-are-inferred),
and you can watch them work on a synthetic schema in the [example on /check](/check?example=sample). The code is open
source (MIT) in the [repository](https://github.com/Krusmaster/fabric-backend).

Krusgraph is in public preview. It is independent and not a Microsoft product.
