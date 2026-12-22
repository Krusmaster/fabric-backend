---
title: Before Anything Is Created, You See the List
date: 2026-12-22
description: Every creating step in Krusgraph answers with a dry run first, the Fabric items it would create by name. Nothing changes until you confirm.
image: /static/workload-shots/model-preview-cards.webp
image_alt: The dry run in the Krusgraph item on the synthetic shop schema: one card per item it would create, a silver notebook, gold views, a pipeline, a semantic model, a report, an API for GraphQL, an ontology and a data agent, and a Create button.
tags: Microsoft Fabric, Power BI, Dry run
---
# Before Anything Is Created, You See the List

Many tools that build things for you ask for trust first and show the result afterwards. Krusgraph does it the other way
round.

Every creating step answers with a dry run: the items it would create in your Fabric workspace, one by one, by name. A
semantic model. A report. An API for GraphQL. Notebooks and a pipeline. Nothing has changed at that point.

You read the list. You change what you do not like. Only when you confirm those names is anything created, as ordinary
Fabric items you open and edit like any other. A separate step, `verify_build` (experimental), reads back what was built
and compares it with the dry run.

The picture is that list in the Krusgraph item, on the synthetic shop schema.

## Why it works this way

This is how tools that act on your behalf should behave, whether a person or an AI assistant is driving: say what you
are about to do, wait, do it, then show that it matches.

The steps, in the docs: [What is a dry run in Krusgraph?](/docs/answers/what-is-a-dry-run-in-krusgraph) and the tutorial
[Dry run, then Create](/docs/tutorials/dry-run-then-create).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
