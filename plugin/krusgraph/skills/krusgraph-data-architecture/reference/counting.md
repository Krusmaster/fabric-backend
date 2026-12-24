# Counting: checks on the rows

Each check returns counts only. Replace the table and column names; for a composite key, list every key column. The
SQL is plain ANSI and runs, with small changes, on most engines (T-SQL, Spark SQL, PostgreSQL).

## 1. Is the key unique and never empty?

```sql
SELECT COUNT(*) AS row_count,
       SUM(CASE WHEN k1 IS NULL OR k2 IS NULL THEN 1 ELSE 0 END) AS empty_key_rows
FROM   t;

SELECT COUNT(*) AS keys_with_several_rows
FROM  (SELECT k1, k2 FROM t GROUP BY k1, k2 HAVING COUNT(*) > 1) d;
```

The key holds when `empty_key_rows` and `keys_with_several_rows` are 0. Drop the outer `COUNT(*)` of the second query
to see which keys repeat.

## 2. Orphans: references that find no row

```sql
SELECT COUNT(*) AS rows_with_value,
       SUM(CASE WHEN p.k1 IS NULL THEN 1 ELSE 0 END) AS orphans
FROM   child c
LEFT JOIN parent p ON p.k1 = c.r1 AND p.k2 = c.r2
WHERE  c.r1 IS NOT NULL AND c.r2 IS NOT NULL;
```

An empty reference is not an orphan; it means "no reference". In SAP a blank or all-zero value usually means the same
(the SAP system files say so on each link it applies to). Count the empty and the blank references as their own figure,
so that "no orphans" is not read as "every row has a parent".

## 3. Multiple matches: references that find more than one row

```sql
SELECT COUNT(*) AS references_with_several_matches
FROM  (SELECT k1, k2 FROM parent GROUP BY k1, k2 HAVING COUNT(*) > 1) d
JOIN  (SELECT DISTINCT r1, r2 FROM child) c ON c.r1 = d.k1 AND c.r2 = d.k2;
```

Here `k1, k2` are the parent columns the join uses. Any count above 0 means the join multiplies rows. The usual cause is
a join on part of the parent's key.

## 4. The sum before and after the join

```sql
SELECT (SELECT SUM(amount) FROM header)                        AS before_join,
       (SELECT SUM(h.amount) FROM header h JOIN item i
               ON i.k1 = h.k1 AND i.k2 = h.k2)                 AS after_join;
```

If `after_join` is larger, the join repeats the header amount. Sum at the amount's own grain first.

## 5. Rows per reference: the direction of a hop

```sql
SELECT MAX(n) AS most_rows_per_reference,
       SUM(CASE WHEN n > 1 THEN 1 ELSE 0 END) AS references_with_several_rows
FROM  (SELECT r1, r2, COUNT(*) AS n FROM child GROUP BY r1, r2) d;
```

`most_rows_per_reference` above 1 means the hop from parent to child goes from one to many: an amount on the parent
is repeated after it. Run it for each hop of a chain of joins.

## 6. The count before and after the join

```sql
SELECT (SELECT COUNT(*) FROM header)                           AS things,
       (SELECT COUNT(*) FROM header h JOIN item i
               ON i.k1 = h.k1 AND i.k2 = h.k2)                 AS joined_rows,
       (SELECT COUNT(*) FROM (SELECT DISTINCT h.k1, h.k2 FROM header h JOIN item i
               ON i.k1 = h.k1 AND i.k2 = h.k2) d)              AS things_after_join;
```

`joined_rows` counts items. `things_after_join` counts the headers that have at least one item; when it is lower
than `things`, the inner join dropped headers without items. With a single key column,
`COUNT(DISTINCT h.k1)` gives the same figure.

## Format checks between systems

Before counting a link between two systems, count how many values are found as they are, and how many after removing
leading zeros:

```sql
SELECT (SELECT COUNT(*) FROM a WHERE EXISTS (SELECT 1 FROM b WHERE b.id = a.id)) AS found_as_is,
       (SELECT COUNT(*) FROM a WHERE EXISTS (SELECT 1 FROM b
               WHERE TRIM(LEADING '0' FROM b.id) = TRIM(LEADING '0' FROM a.id))) AS found_without_leading_zeros;
```

`TRIM(LEADING ... FROM ...)` is the ANSI form and is documented for PostgreSQL, Spark SQL and SQL Server 2022 and
later; try it on one value first. A two-argument `LTRIM` is not portable: PostgreSQL and SQL Server take the text
first and the characters second, Spark SQL the characters first. Where neither works, cast numeric text to a number on
both sides instead. A value of only zeros becomes empty text; decide whether that is a key or "no reference". Do the
same with `UPPER` and `TRIM` for case and spaces.

## With Krusgraph

`Krusgraph:validate_plan` runs the first three checks for every key and link of a plan in one call and reports counts
only; `Krusgraph:suggest_relationships` counts how many values of a candidate column are found in the other table.
