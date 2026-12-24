---
title: Four Counts to Run Before You Trust a Relationship in a Lakehouse
date: 2026-12-22
description: A lakehouse enforces no primary or foreign keys. Four SQL counts on the SQL analytics endpoint tell you whether a relationship holds before you build on it.
tags: Microsoft Fabric, Lakehouse, SQL, Power BI
---
# Four Counts to Run Before You Trust a Relationship in a Lakehouse

A lakehouse does not enforce primary or foreign keys, so a relationship in a semantic model is only as good as the
assumption behind it. These are four counts to run on the SQL analytics endpoint before you build on a relationship.
Replace `parent`, `child` and the key columns with your own.

## 1. Is the key unique on the "one" side?

```sql
SELECT parent_key, COUNT(*) AS n
FROM parent
GROUP BY parent_key
HAVING COUNT(*) > 1;
```

Any row returned means the "one" side is not one. In Power BI that becomes a many-to-many relationship or a refresh
error, depending on the storage mode. A common cause: the real key has a second part (a company, a client or a version
column).

## 2. Are there empty keys?

```sql
SELECT
  SUM(CASE WHEN parent_key IS NULL THEN 1 ELSE 0 END) AS empty_parent_keys,
  (SELECT SUM(CASE WHEN parent_key IS NULL THEN 1 ELSE 0 END) FROM child) AS empty_child_keys
FROM parent;
```

Empty keys on the child side end up on the blank row of the dimension. That is fine if you expect it and a surprise if
you do not.

## 3. Do all references have a matching row?

```sql
SELECT COUNT(*) AS without_parent
FROM child c
LEFT JOIN parent p ON p.parent_key = c.parent_key
WHERE c.parent_key IS NOT NULL AND p.parent_key IS NULL;
```

Compare the result with the row count of `child`. A few usually mean late-arriving data. Many usually mean the two
columns only share a name.

## 4. How many child rows per parent?

```sql
SELECT MAX(n) AS max_rows, AVG(1.0 * n) AS avg_rows
FROM (SELECT parent_key, COUNT(*) AS n FROM child GROUP BY parent_key) x;
```

This is the one that explains doubled totals. If the amount you want to sum lives on the parent and you join to the
child, each parent amount is repeated once per child row. Either sum the amount on the parent table through the
relationship, or move the measure to the grain where the amount lives. The longer version is in
[Why your Fabric totals double when you join orders to order lines](/blog/fabric-totals-double-after-join).

## Two habits

- Run the counts on the whole table, not on a sample. Duplicates hide in old data.
- Write the results down next to the relationship, with the date. The data will change, and you will want to know what
  was true when you decided.

Microsoft's guidance on the [star schema](https://learn.microsoft.com/en-us/power-bi/guidance/star-schema) and on
[many-to-many relationships](https://learn.microsoft.com/en-us/power-bi/guidance/relationships-many-to-many) in Power BI
is the background reading for all of this.

The queries above need nothing but the SQL endpoint. Krusgraph runs the same kinds of counts on Fabric tables and keeps
them next to each proposed relationship; the [example on /check](/check?example=sample) shows them on synthetic data.
Krusgraph is independent and not a Microsoft product. Open source (MIT).
