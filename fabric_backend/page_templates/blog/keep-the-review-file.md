---
title: "Why Are These Two Tables Joined Like That? Keep the Review File"
date: 2026-12-22
description: Relationship decisions usually leave no trace. A Krusgraph review file keeps each key and link with its rule, its count and the person's decision.
image: /static/business-first-simple-trace.svg
image_alt: A sketch of seven steps from a decision back to the data: the decision, the number, what it means, the model, the checked links, the yes and the rows.
tags: Data governance, Microsoft Fabric, Data engineering
---
# Why Are These Two Tables Joined Like That? Keep the Review File

Six months from now, someone will ask why two tables are joined the way they are.

The honest answer in most data platforms: the person who decided has moved on, and the reasoning was never written down.

## A decision that leaves a trace

In Krusgraph every plan can be saved as a review file in your own repository:

- each key and relationship, with the rule that proposed it,
- the count on the rows on the day it was checked,
- what a person accepted or rejected, and what is still open,
- the checks that were not run, marked as not checked, not as passed.

It is a plain JSON file with a short Markdown report. You can read it without Krusgraph, put it through a pull request,
and compare it with the next run. It holds names, types, rules, decisions and counts, and no row values.

It will not make a decision right. It makes it visible, and that is what the next person needs.

More: [Keep your review](/docs/explore-and-check/keep-your-review).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
