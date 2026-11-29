# Counting: four checks on the rows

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

An empty reference is not an orphan; it means "no reference". In SAP a blank or all-zero value usually means the same.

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

## Format checks between systems

Before counting a link between two systems, count how many values are found as they are, and how many after removing
leading zeros:

```sql
SELECT (SELECT COUNT(*) FROM a WHERE EXISTS (SELECT 1 FROM b WHERE b.id = a.id)) AS found_as_is,
       (SELECT COUNT(*) FROM a WHERE EXISTS (SELECT 1 FROM b
               WHERE LTRIM(b.id, '0') = LTRIM(a.id, '0')))                  AS found_without_leading_zeros;
```

`LTRIM` with a second argument exists in PostgreSQL, Spark SQL and SQL Server 2022 and later; elsewhere cast numeric
text to a number on both sides instead. Do the same with `UPPER` and `TRIM` for case and spaces.

## With Krusgraph

`Krusgraph:validate_plan` runs the first three checks for every key and link of a plan in one call and reports counts
only; `Krusgraph:suggest_relationships` counts how many values of a candidate column are found in the other table.
