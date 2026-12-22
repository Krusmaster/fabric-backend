---
title: "Business First: Who Does What Above and Under the Fabric Hood"
date: 2026-12-04
description: The person who owns the question asks, says yes and decides. Krusgraph does the Fabric work under the hood by fixed rules, and numbers can be followed back.
image: /static/business-first-simple-hood.svg
image_alt: "A sketch: you ask, say yes and decide. Under the Fabric hood, before your yes: find the tables, check every link and catch the traps; after your yes: build and check."
tags: Business, Microsoft Fabric, Power BI
---
# Business First: Who Does What Above and Under the Fabric Hood

A finance controller should not have to learn lakehouses, keys and joins to get a number they can stand behind.

The person who owns the question knows it, knows what the answer means and what to do with it. The rest is mechanics.
That is the approach in Krusgraph: the business need first, the Fabric work under the hood.

## You do three things

1. Ask, in your own words.
2. Say yes, after reading what will be built and what it stands on.
3. Decide.

Under the hood, before your yes: find the tables, count every link on the rows, catch the traps that make a number
wrong. After your yes: build, read back and compare with the dry run. Fixed rules, shown as counts.

## Who does what

Can the business own its own data? Yes, but not without IT.

- **You, who own the question:** the question, what each KPI means, yes or no to what is built, and the decision.
- **IT, once:** consent to Krusgraph's sign-in, a workspace on a Fabric capacity, and the data in place in OneLake.
- **Krusgraph:** finds and maps the tables, counts keys and links on the rows, builds after your yes, and shows each step
  with its rule and its count.

![A sketch in three columns of who does what: you, the business owner; your IT, once; and Krusgraph.](/static/business-first-simple-owners.svg)

This is not a way around IT. Everything runs with your own sign-in and your own permissions in Fabric, and what is built
are ordinary Fabric items in your workspace, which IT can review. What each step needs is in
[Permissions in plain words](/docs/krusgraph-for-fabric/permissions-in-plain-words).

## Every number can be followed back

"Where does that number come from?" You should be able to answer that without calling the person who built the report.
In seven steps:

1. The decision.
2. The number in the report.
3. What the KPI means, as its owner wrote it.
4. The model.
5. The links, each with the rule that found it and the count that checked it.
6. Your yes, kept as a file ([Keep your review](/docs/explore-and-check/keep-your-review)).
7. The rows in your own Fabric, where the counts were taken.

Where it stands: today you follow a number back by reading these records; there is no single button for it. The
examples use synthetic data, and there are no customer measurements yet.

The longer version, with the detailed sketches: [Business first](/docs/why/business-first).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
