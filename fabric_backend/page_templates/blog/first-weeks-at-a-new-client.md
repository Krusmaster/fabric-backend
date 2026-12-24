---
title: "For Consultancies: The First Weeks at a New Client's Fabric"
date: 2026-12-22
description: In the first weeks of a Fabric project someone works out how the client's tables connect. Krusgraph does that step by rules and hands over a review file.
tags: Consulting, Microsoft Fabric, Power BI, Data engineering
---
# For Consultancies: The First Weeks at a New Client's Fabric

A question for people who deliver Microsoft Fabric projects: in the first weeks at a new client, how do you find out how
their tables connect?

It often goes like this. Someone on the team reads column names, asks the one person at the client who knows, sketches
the relationships, and starts building. The checking happens later, when a total looks wrong.

## The first step, written down

Krusgraph is built for that first step. It reads the tables, proposes keys and relationships by fixed rules, counts each
one on the rows, and hands you a review file with the plan, the decisions and the counts. For the hand-over there is a
data dictionary from the same plan. What you build afterwards is ordinary Fabric items in the client's own workspace,
with the client's own sign-in and permissions.

If you would like to try it in a running project and say where it falls short, [ask for a pilot](/partners).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
