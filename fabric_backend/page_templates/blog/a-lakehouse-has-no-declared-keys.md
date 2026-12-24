---
title: A Lakehouse Does Not Know Which Column Is a Key
date: 2026-12-22
description: In a Fabric lakehouse nothing declares or enforces how tables belong together. Someone works it out, usually from names. Why that step needs counts.
image: /static/blog/shop-sample-map.webp
image_alt: The map of the synthetic shop sample: seven tables, each key with the rule that found it (K2, K5, K3 for no key) and each link with its rule R1, one dashed link left for a person to decide.
tags: Microsoft Fabric, Lakehouse, Data engineering
---
# A Lakehouse Does Not Know Which Column Is a Key

In a classic database, somebody declared the primary and foreign keys, and the database refused rows that broke them.
In a Microsoft Fabric lakehouse the tables arrive from several systems, and nothing declares or enforces how they
belong together.

So before anyone builds a semantic model, a pipeline or an API, a person works it out. Usually from column names.
Usually alone. Usually once, and then it lives in that person's head.

## The step before the model

That is the step Krusgraph works on. Not the modelling itself, but the step before it:

- which columns are keys,
- which tables connect, and through which columns,
- and does that hold on the rows?

The relationship that looks obvious from the names is the one nobody counts. A column called `customer_id` in two
tables is a good guess. Whether every value in one of them has a matching row in the other, and whether the "one" side
really has one row per key, is a question for the data, not for the names.

## What a counted answer looks like

The picture above is the map of the synthetic shop sample on [/check](/check?example=sample): every key carries the
rule that found it, every link carries its rule, a table with no key says so, and the one link the rules could not
settle is drawn dashed, as a suggestion for a person to accept or skip. The counts behind the map run in your browser on
synthetic files, with no account.

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
