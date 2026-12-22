---
title: "A Total That Is Too High and No Error Anywhere: Grain or Relationship?"
date: 2026-12-22
description: A measure sums too high, refresh succeeds and nothing is flagged. It is one of three causes, each with its own test and its own fix.
tags: Power BI, Microsoft Fabric, Data modelling
---
# A Total That Is Too High and No Error Anywhere: Grain or Relationship?

The symptom: a measure gives a total that is too high. Often about double, sometimes far more. Visuals render, refresh
succeeds, nothing is flagged.

It is one of three things, and they need different fixes.

## A. The amount is on the header, the measure sums it over the lines

An order has one freight amount and five lines. If your fact table is at line grain and freight was copied onto every
line upstream, `SUM` gives five times the freight.

**How to tell:** pick one order and look at the raw rows. Is the amount identical on every line?

**Fix:** keep header amounts in a table at header grain, related to the line table through the order, and sum them
there. Or allocate the amount across the lines upstream, on purpose.

## B. The "one" side of a relationship is not one

The dimension has two rows for the same key: a changed name, a second company, a historical version.

**How to tell:** count the key in the dimension table. If any key appears twice, that is it. Power BI may already have
made the relationship many-to-many without you noticing.

**Fix:** find out what the second row is. If it is history, you need the current row only, or a key that includes the
version. If it is a second company, the company belongs in the key.

## C. A join upstream multiplied the rows before the data reached the model

Somebody joined two "many" tables in a view or a notebook, for example invoices to payments, and every invoice now
appears once per payment.

**How to tell:** compare the row count of the table with the row count of its source. If the table has more rows than
the thing it claims to describe, the multiplication happened upstream.

**Fix:** it cannot be fixed in DAX in a way you will want to maintain. Fix the view.

## One habit that prevents all three

Before building on a relationship, write down three numbers: the rows on each side, the duplicates of the key on the
"one" side, and the largest number of "many" rows per "one" row. If the last number surprises you, stop there. The SQL
for each is in [Four counts to run before you trust a relationship](/blog/four-counts-before-you-trust-a-relationship).

Microsoft's [star schema guidance](https://learn.microsoft.com/en-us/power-bi/guidance/star-schema) for Power BI covers
the modelling side of this.

Everything above can be done by hand. Krusgraph runs these counts on Fabric tables; it is independent and not a
Microsoft product. Open source (MIT).
