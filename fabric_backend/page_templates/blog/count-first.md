---
title: "Count First: The Idea Behind Krusgraph"
date: 2026-12-22
description: Every proposed key and relationship names its rule and is counted on your own rows. What a count shows, and what it does not.
image: /static/workload-shots/model-review.webp
image_alt: The Krusgraph item's review step on the synthetic shop schema: 13 checks passed, 0 failed, 0 not checked, one open question about the audit_log table, and the map of tables and links with their rules.
tags: Microsoft Fabric, Power BI, Data engineering
---
# Count First: The Idea Behind Krusgraph

Count first. That is the whole idea behind Krusgraph, in two words.

- Every proposed key and every proposed relationship names the rule that found it.
- Each one is counted on your own rows: empty values, duplicates, references with no matching row, totals that would
  double in a join.
- A column that could mean two things is reported, not guessed.
- What the counts leave open, a person decides.
- Nothing is built until you have seen a dry run and said yes.

## What a count tells you

A count does not tell you that the model means the right thing. It tells you whether the data agrees with the plan
today. That is less than a promise and more than a hunch, and it is what you want before putting your name on a
number.

That is why the review keeps the two apart: what a person decided (accepted, rejected or open) and what the counting
found (passed, failed, not checked). An accepted relationship can fail its count, and a passing count does not make a
relationship mean the right thing.

The picture is the review step of the Krusgraph item on the synthetic shop schema: the counts, the one open question,
and the map they belong to.

More: [Review, check, then create](/docs/explore-and-check/review-check-then-create) and
[How relationships are inferred](/docs/concepts/how-relationships-are-inferred).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
