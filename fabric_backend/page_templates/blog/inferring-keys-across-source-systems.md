---
title: Six Things That Go Wrong When You Infer Keys in Lakehouse Tables
date: 2026-12-22
description: Lessons from writing rules that propose keys and relationships for tables landed in a Fabric lakehouse from several systems, and checking them on the rows.
tags: Microsoft Fabric, Lakehouse, Data engineering, ERP
---
# Six Things That Go Wrong When You Infer Keys in Lakehouse Tables

Krusgraph proposes keys and relationships for tables landed in a Microsoft Fabric lakehouse, by fixed rules, and checks
the proposals against the rows. Writing those rules meant getting a few things wrong first. These are the ones worth
knowing about even if you never use Krusgraph.

## 1. The key that is only unique per company

ERP tables often carry a client or company column first. The id is unique within a company and repeats across them.
A rule that reads names alone proposes the id by itself. It looks right on a single-company test set and fails on a
real-shaped one. Krusgraph's row rule now takes a client column that leads the table as part of the key, and a company
column that leads the table and repeats in the rows.

## 2. Same name, different thing

Two systems both have a "customer id". They are not the same customers. A name match across systems is a candidate,
nothing more, until the values overlap on the rows. These are reported as "could mean two things", and the choice is
left to a person.

## 3. Different name, same thing

The opposite case, and the harder one. The CRM stores the ERP's customer number in a field with an unrelated name. No
name rule finds it. Value overlap does, but only if you compare the right pairs, and comparing every pair of columns
across two systems is heavy work for the capacity.

## 4. A sample lies about uniqueness

Duplicates cluster in old or migrated data. A count on the first rows can say "unique" for a key that is not. Count over
the whole table, and accept that it uses capacity.

## 5. "Not checked" is not "passed"

When a count cannot run, the tempting thing is to show the relationship without a warning. Krusgraph's review keeps
separate states for a count: passed, failed, not checked, and stale when the table's columns changed since.

## 6. Headers and lines

The relationship was right, the key was right, and the total still doubled, because the amount lived on the header and
the measure summed it over the lines. A relationship check alone does not catch that; you need the number of rows per
parent, and to know where the amount lives. More in
[A total that is too high and no error anywhere](/blog/total-too-high-grain-or-relationship).

## Open questions

Some of this has no settled answer yet: whether a composite key is best concatenated in silver or replaced by a
surrogate key when a semantic model wants a single column, and how to compare candidate columns across two systems
without comparing every pair. If you have a good answer, [tell us](/support).

Krusgraph is independent and not a Microsoft product. Open source (MIT): the rules are in the
[repository](https://github.com/Krusmaster/fabric-backend).
