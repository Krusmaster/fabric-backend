# The mathematics behind the rules and checks

<!-- 2026-12-24, round MATH1. The site's page /docs/concepts/the-mathematics-behind-the-rules-and-checks is cut from
this file (pages.algorithms_md): everything after the marker below, with each "## " heading as a "#### " heading.
Every number in an example is recomputed from the synthetic samples by tests/test_math1_docs.py, and every formula is
typeset from fabric_backend/page_templates/ALGORITHMS.math.json (tools/render_math.py). -->

<!-- site:start -->

Each algorithm below is described three ways: the mathematics (what the rule or check computes, as a formula), the
code (the function and the SQL the engine sends) and how Krusgraph uses the result. The examples run on the synthetic
shop sample (`fabric_backend/seed.py`: 7 tables, 60 orders, 134 order lines), the SAP-shaped sample
(`fabric_backend/sap_sample.py`) and the three-system customer sample (`seed.RECORDS`); a test recomputes every number
on this page from those samples.

The counts are counts on the rows as they are at the moment of the call. A count that holds today says nothing about
tomorrow's rows, and a name rule says what a name suggests, not what the data means. Where a check stops short of what
it might seem to say, the section says so under **What it does not tell you**.

## Notation

| Symbol | Meaning |
| --- | --- |
| $G = (V, E)$ | the plan as a directed graph: tables are nodes, a relationship $e = (A \to B)$ points from the many side $A$ to the one side $B$ |
| $T$, $\lvert T \rvert$ | a table as the multiset of its rows today, and its number of rows |
| $t[X]$ | the values of the columns $X$ in row $t$ |
| $K \subseteq \operatorname{cols}(T)$ | a key candidate: one column or several |
| $\pi_X(T)$ | the projection: the set of distinct values of $X$ in $T$ (a set, so duplicates count once) |
| $\sigma_\varphi(T)$ | the rows of $T$ for which the condition $\varphi$ holds |
| $S_F$ | the rows of a source table $S$ with a value in every column of $F$ (no NULL; for SAP, no blank) |
| $\operatorname{n}(c)$ | a column or table name, normalised: lower case, without separators, without a shared leading word |
| $w(e)$, $c(e)$ | the certainty of a relationship from its rule, and its cost $c(e) = 1 / w(e)$ |
| $\deg^{+}(v)$, $\deg^{-}(v)$ | the references leaving a table and the references pointing at it |

## Keys by name: rules K0 to K5

**The mathematics.** Each table $T$ gets at most one key, from the first rule in a fixed order that gives one:

$$
\kappa(T) =
\begin{cases}
K_{\text{K1}} & \text{if the caller passes } \texttt{keys} \text{ for } T\\
K_{\text{K0}} & \text{else if the source declares a primary key}\\
K_{\text{pack}} & \text{else if a knowledge pack knows } T\\
\lbrace c^{*} \rbrace & \text{else if } H(T) \neq \varnothing \quad \text{(K2)}\\
\lbrace r, \ell \rbrace & \text{else if a reference } r \text{ and a line number } \ell \text{ exist} \quad \text{(K5)}\\
\lbrace r_1, \dots, r_m \rbrace & \text{else if the first } m \ge 2 \text{ columns are references} \quad \text{(K4)}\\
\varnothing & \text{otherwise} \quad \text{(K3)}
\end{cases}
\tag{1}
$$

For K2, let $B(T)$ be the base names of $T$ (its singular forms, without a kind prefix such as `dim_`, without a
trailing `header`) and $\Sigma = \lbrace \text{id}, \text{key}, \text{code}, \text{nr}, \text{no}, \text{sk}, \text{bk} \rbrace$
the key suffixes. The candidate names and the hits are

$$
\begin{aligned}
N(T) &= \lbrace \text{id}, \text{no}, \text{nr} \rbrace \cup \lbrace b \Vert s : b \in B(T),\ s \in \Sigma \rbrace,\\
H(T) &= \lbrace c \in \operatorname{cols}(T) : \operatorname{n}(c) \in N(T) \rbrace,
\end{aligned}
\tag{2}
$$

where $b \Vert s$ is the name $b$ followed by the suffix $s$. The rule takes $c^{*}$, the most specific hit: a name
other than a bare `id` first, then the shortest. When $H(T)$ is empty the same is tried through the synonym table, an
abbreviation of the table's name and the last word of a name of two words or more. Deciding $\kappa(T)$ looks at each
column a fixed number of times, so a schema with $C$ columns in all takes $O(C)$ steps for K2, plus $O(C \cdot \lvert V \rvert)$
for the abbreviation and last-word cases, which compare with the other tables' names.

**In code.** `fabric_backend/infer.py`: `infer_keys` (K0, K1, the pack, K2), `composite_keys` (K5, then K4),
`_key_candidates` builds $N(T)$:

```python
c = {"id", "no", "nr"} if not synonyms else set()
for b in (_canon_bases(table) if synonyms else _bases(table)):
    c.update(b + suf for suf in _SUFFIXES)          # _SUFFIXES = ("id", "key", "code", "nr", "no", "sk", "bk")
hits = [c for c in t.column_names if bare[c] in cands]
hits.sort(key=lambda c: (bare[c] == "id", len(c)))  # the most specific name first
```

**How Krusgraph uses it.** `plan_backend` writes each key with the rule that gave it, and every later step
(`validate_plan`, the drafts, the editor's map) reads that rule. On the shop sample $B(\texttt{orders}) \ni \text{order}$,
so $\texttt{order\_id} \in H(\texttt{orders})$ and the key is `order_id` (K2). `categories` has the column `id`, a
member of $N(T)$ for every table, so its key is `id` (K2). `order_items` has no column named after itself; it has
the reference `order_id` and the line number `line_no`, so K5 gives $\lbrace \texttt{order\_id}, \texttt{line\_no} \rbrace$.
`audit_log` matches no rule and gets no key (K3). Of the 7 tables, 6 get a key.

**What it does not tell you.** A name rule says only that a column is named like a key. Whether it is unique is
counted by `validate_plan` (below).

## Relationships by name: rules R0 to R4

**The mathematics.** For a column $c$ of table $A$ that is not $A$'s own single-column key, the rules collect the
tables $c$ could point at. With $\operatorname{Ref}(B) = \lbrace b \Vert s : b \in B(B),\ s \in \Sigma \rbrace$ and $k_B$ the
single key column of $B$:

$$
\begin{aligned}
\mathcal{T}_{\text{R1}}(c) &= \lbrace B \in V \setminus \lbrace A \rbrace : \lvert \kappa(B) \rvert = 1,\ \operatorname{n}(c) \in \operatorname{Ref}(B) \rbrace,\\
\mathcal{T}_{\text{R2}}(c) &= \lbrace B \in V \setminus \lbrace A \rbrace : \operatorname{n}(c) = \operatorname{n}(k_B) \neq \text{id} \rbrace,
\end{aligned}
\tag{3}
$$

and R4 tries the same shapes through the synonym table, a role word before the name and an abbreviation. The first
non-empty set in the order R1, R2, R4 is $\mathcal{T}(c)$; when it has more than one table, the one whose key carries
$c$'s suffix is kept if that leaves one. R2 leaves out every bare name of a table's own number, not only `id`: `no`, `number`,
`rowid`, `recid` and their like.
A role or an abbreviation can fit the column's own table too. If the own table is named after one of the others, nothing
changes. If every other table is named after the own one, the column is unlinked: `transaction.tranid` is the document's own
number, not a `transactionline`. Otherwise it is ambiguous. Then

$$
\text{outcome}(c) =
\begin{cases}
\text{the relationship } (A, c) \to (B, k_B) & \text{if } \mathcal{T}(c) = \lbrace B \rbrace\\
\text{ambiguous, listed, not applied} & \text{if } \lvert \mathcal{T}(c) \rvert \ge 2\\
\text{unlinked} & \text{if } \mathcal{T}(c) = \varnothing
\end{cases}
\tag{4}
$$

R3 links a composite key: $A \to B$ when every column of $\kappa(B)$, with $\lvert \kappa(B) \rvert \ge 2$, has a namesake in
$A$. R0 is a declared foreign key; only a `confirmed` entry or a pack link for the same column comes before it. The name indexes $\operatorname{Ref}(B)$ are built once in hash tables,
so R1 and R2 take $O(C)$ lookups for $C$ columns; R3 compares every table with every composite key,
$O(\lvert V \rvert^{2} \cdot k)$ for keys of at most $k$ columns.

**In code.** `fabric_backend/infer.py`: `infer_relationships`. The index for R1 and the decision of (4):

```python
for t, k in single_key.items():
    for cand in _ref_candidates(t):
        by_ref_name.setdefault(cand, []).append(t)
...
targets = [b for b in by_ref_name.get(n, []) if b != t.name]          # R1
if len(targets) > 1:
    ambiguous.append({"table": t.name, "column": c, "candidates": targets, "rule": rule})
```

**How Krusgraph uses it.** `plan_backend` returns the relationships with their rules, and the ambiguous columns
apart, so a person decides them with `confirmed`. On the shop sample R1 gives 6 relationships, among them
$\texttt{order\_items.order\_id} \to \texttt{orders}$ because $\text{orderid} \in \operatorname{Ref}(\texttt{orders})$.
The column `orders.ship_to_id` has $\mathcal{T}(c) = \varnothing$: no table is called `ship_to`, so it stays unlinked
and `suggest_relationships` looks at it (below). On the SAP-shaped sample, R3 gives the custom table `ZSD_ORDER_EXT`
3 relationships at once, to `VBAK`, `LIKP` and `VBRK`, because all three are keyed by
$\lbrace \texttt{MANDT}, \texttt{VBELN} \rbrace$: the weakest certainty in the plan ($w = 0.5$), and the rows decide.

**What it does not tell you.** A name match is a guess about meaning. The rows test it, and `confirmed` overrides it.

## The SAP pack lookup

**The mathematics.** A knowledge pack is a finite map from a normalised table name to a documented key, and a list of
documented relationships. With $\operatorname{p}$ the name map and $P$ the pack's relationships:

$$
\begin{aligned}
M &= \lbrace T \in V : \operatorname{p}(\operatorname{n}(T)) \text{ is defined},\ \kappa_{\text{pack}}(T) \subseteq \operatorname{cols}(T) \rbrace,\\
P_M &= \lbrace (A, F) \to (B, K) \in P : A, B \in M,\ F \subseteq \operatorname{cols}(A) \rbrace,
\end{aligned}
\tag{5}
$$

and the pack is applied only when $\lvert M \rvert \ge 2$. Between two tables of $M$ the pack's links replace the name
rules. One dictionary lookup per table: $O(\lvert V \rvert + \lvert P \rvert)$.

**In code.** `fabric_backend/sap_pack.py`: `match` (the condition $\lvert M \rvert \ge 2$ is "None when fewer than two of
its tables are recognised"), `pack_table` (the name map), and `fabric_backend/infer.py`: `_pack`, which hands the keys
and links to `infer_keys` and `infer_relationships` with the rule `SAP pack`.

**How Krusgraph uses it.** `plan_backend` and `sap_pack_draft` say which tables the pack recognised and which links
it could not apply. On the SAP-shaped sample `sap_sd`, 10 of the 12 tables are in $M$ (the two `Z` tables are custom)
and the pack gives 16 relationships, such as $\texttt{VBAP}(\texttt{MANDT}, \texttt{VBELN}) \to \texttt{VBAK}$.

**What it does not tell you.** A pack is a documented convention with a public source. `validate_plan` counts its
links on the rows like any other.

## Keys and links counted in the rows: rules K6, R5 and R6

**The mathematics.** These rules read counts, never values. K6 takes a column $c$ of a keyless table $T$ when

$$
\lvert T \rvert \ge 2, \qquad \lvert \sigma_{c\ \text{is NULL}}(T) \rvert = 0, \qquad \lvert \pi_{c}(T) \rvert = \lvert T \rvert,
\tag{6}
$$

and, when no single column qualifies, the shortest prefix of the first two to four columns that does. R5 and R6 count
the inclusion of a column's values in a key:

$$
\iota(c \to k_B) = \frac{\lvert \lbrace s \in S_c : s[c] \in \pi_{k_B}(B) \rbrace \rvert}{\lvert S_c \rvert},
\qquad \text{apply only if } \iota = 1 \ \text{and}\ \lvert \pi_c(S_c) \rvert \ge 2,
\tag{7}
$$

with the same type family on both sides and exactly one target left; R6 also needs support from the name. One
aggregate statement per table for K6 and one per column for R5 and R6, each a scan of the table:
$O(\lvert S \rvert + \lvert B \rvert)$ with hashing.

**In code.** `fabric_backend/propose.py` (`keys_from_rows`, `links_from_rows`), `fabric_backend/infer.py` (`_r5_check`)
and the statement of `fabric_backend/evidence.py`: `inclusion_sql`:

```sql
SELECT COUNT_BIG(*) AS with_value, COUNT_BIG(t.[k]) AS matched, COUNT_BIG(DISTINCT s.[c]) AS distinct_values
FROM [schema].[S] AS s LEFT JOIN (SELECT DISTINCT [k] FROM [schema].[B]) AS t ON s.[c] = t.[k]
WHERE s.[c] IS NOT NULL
```

`with_value` is $\lvert S_c \rvert$, `matched` the numerator of (7): the target side is `DISTINCT`, so the `LEFT JOIN`
finds at most one row per source row, and `COUNT(t.k)` counts the rows that found one.

**How Krusgraph uses it.** `plan_backend` runs them only with a connection and the row profile on, and lists what it
did not apply under `proposed`, with the counts. The same statement checks candidates in `suggest_relationships`.

**What it does not tell you.** With a `sample`, only the first values are compared and the answer says so. A dense
range of whole numbers fits many keys by chance, so R6 never links whole numbers without a name to support it.

## Counting a plan against the rows: validate_plan

**The mathematics.** Two counts, one for a key and one for a relationship.

A key $K$ of table $T$. Let $n = \lvert T \rvert$, $\nu$ the rows with a NULL in a column of $K$, and
$d = \lvert \pi_K(\sigma_{K\ \text{not NULL}}(T)) \rvert$. Then

$$
\operatorname{unique}(K, T) \iff n > 0 \ \wedge\ \nu = 0 \ \wedge\ d = n,
\qquad \text{duplicates} = n - d.
\tag{8}
$$

A relationship $(S, F) \to (T, K)$. Let $w = \lvert S_F \rvert$ (the source rows with a value) and the orphans

$$
m = \lvert \lbrace s \in S_F : s[F] \notin \pi_K(T) \rbrace \rvert,
\qquad o = \frac{m}{w},
\qquad \operatorname{holds} \iff w > 0 \ \wedge\ m = 0.
\tag{9}
$$

There is no tolerance: one orphan makes the link "does not hold", and the answer gives $m$, $w$ and $o$ as a
percentage with one decimal. When the key of $T$ was counted not unique, a holding link carries a warning, because a
source row can then match more than one target row. The one threshold is for links between two schemas: the review
offers Accept only when at least 95 % of the distinct values and 95 % of the rows with a value find the target key,
$o \le 0.05$ (`cross_links.HOLDS`); below that the candidate stays a finding with its counts.

Why (9) is what the SQL counts: the target side is joined as `SELECT DISTINCT K`, or directly when the same run counted
$K$ unique with no NULLs. Either way each source row meets at most one target row, so the `LEFT JOIN` has exactly $w$
rows, and the joined key column is NULL exactly for the $m$ orphans. Each count is one scan of each table:
$O(\lvert S \rvert + \lvert T \rvert)$ with a hash join. The relationships of one source table are counted in one
statement when there are two or more of them.

**In code.** `fabric_backend/evidence.py`: `validate`, `key_sql`, `relationship_sql`, `key_verdict`,
`relationship_verdict`:

```sql
SELECT COUNT_BIG(*) AS n, SUM(CASE WHEN [K] IS NULL THEN 1 ELSE 0 END) AS nulls,
  (SELECT COUNT_BIG(*) FROM (SELECT DISTINCT [K] FROM [schema].[T] WHERE [K] IS NOT NULL) AS d) AS distinct_keys
FROM [schema].[T]
```

```sql
SELECT COUNT_BIG(*) AS with_value, SUM(CASE WHEN t.[K] IS NULL THEN 1 ELSE 0 END) AS orphans
FROM [schema].[S] AS s LEFT JOIN (SELECT DISTINCT [K] FROM [schema].[T]) AS t ON s.[F] = t.[K]
WHERE s.[F] IS NOT NULL
```

```python
unique[table] = n > 0 and nulls == 0 and distinct == n                # (8)
pct = round(100 * orphans / with_value, 1)                            # o in (9), as a percentage
```

**How Krusgraph uses it.** `validate_plan` answers each key and link with its counts and a verdict; the editor shows
them as passed, warning or failed, and the semantic model, `analyze_schema` and the drafts read them. On the shop
sample: `orders` has $n = 60$, $\nu = 0$, $d = 60$, so `order_id` is unique; `order_items` has $n = 134$ and its key
$\lbrace \texttt{order\_id}, \texttt{line\_no} \rbrace$ has $d = 134$. The column `order_id` alone would have
$d = 60$ in those 134 rows: $n - d = 134 - 60 = 74$ duplicates, so it is no key of `order_items`. Every one of the 6
relationships holds, for instance $\texttt{order\_items.order\_id} \to \texttt{orders}$ with $w = 134$, $m = 0$. A link
with orphans: `orders.ship_to_id` counted against `customers.customer_id` has $w = 60$ and 35 matches, so

$$
m = 60 - 35 = 25, \qquad o = \frac{25}{60} \approx 0.4167 = 41.7\,\%.
$$

**What it does not tell you.** The counts are over today's rows. A key unique in 60 rows can repeat in the 61st, and a
link with no orphans can still mean something else than its name says. Power BI does not enforce these conditions
either: Learn says "Model relationships don't enforce data integrity", and a value without a match becomes a blank
row on the one side
([Model relationships in Power BI Desktop](https://learn.microsoft.com/power-bi/transform-model/desktop-relationships-understand)).

## The total that doubles: rows per header

**The mathematics.** Take a many-to-one link from a line table $L$ to a header table $H$, and an amount $a_h$ on each
header row $h$. The number of line rows of $h$ is

$$
n_h = \lvert \lbrace \ell \in L : \ell[F] = h[K] \rbrace \rvert .
$$

A sum of the header's amount over the joined rows counts each header once per line:

$$
\sum_{(\ell, h) \in L \bowtie H} a_h = \sum_{h \in H} n_h \, a_h
\qquad \text{whereas the total is} \qquad \sum_{h \in H} a_h .
\tag{10}
$$

The two agree for every choice of amounts exactly when $n_h \le 1$ for every $h$ with $a_h \neq 0$. When
$n_{\min} = n_{\max} = n$ the joined sum is exactly $n$ times the total. Otherwise the factor is a weighted mean of the
$n_h$, so for positive amounts it lies between the smallest and the largest:

$$
\frac{\sum_h n_h a_h}{\sum_h a_h} \in [\, n_{\min}, n_{\max} \,] .
\tag{11}
$$

The check counts the fan-out per header that exists, with $\bar{n} = \frac{1}{\lvert H' \rvert}\sum_{h \in H'} n_h$ over
the headers $H'$ that have lines, and reports $\bar{n}$, $n_{\min}$ and $n_{\max}$. It is one `GROUP BY` over $L$:
$O(\lvert L \rvert)$.

**In code.** `fabric_backend/amounts.py`: `header_amounts` finds the amounts by name and type, `lines_per_header_sql`
counts:

```sql
SELECT COUNT_BIG(*) AS headers, AVG(1.0 * n) AS avg_lines, MIN(n) AS min_lines, MAX(n) AS max_lines
FROM (SELECT [F], COUNT_BIG(*) AS n FROM [schema].[L] WHERE [F] IS NOT NULL GROUP BY [F]) AS g
```

The answer says "times too large" only when `min_lines == max_lines > 1`, and "correct today" when `max_lines <= 1`,
the two cases of (10) and (11).

**How Krusgraph uses it.** `validate_plan` returns it under `amount_levels`; the semantic model draft does not sum such
a column by default, and the gold views and `answer_query_draft` sum it at the header's level. On the shop sample the
link `order_items.product_id → products` carries the amount `products.list_price`: 8 products have between 13 and 27
order lines each, $\bar{n} = 134 / 8 = 16.75$. The products' prices add up to 1666.6, but the same column summed over
the 134 joined rows gives

$$
\sum_{h} n_h \, a_h = 22610.9, \qquad \frac{22610.9}{1666.6} \approx 13.57 \in [\, 13, 27 \,] .
$$

The orders have $\bar{n} = 134 / 60 \approx 2.23$ lines on average: the shop's order amount is quantity times price summed over
the lines (`order_amount_measures`), so there is no header amount to repeat.

**What it does not tell you.** The check says where a sum can be too large. Whether a report sums the column that way
is not in the plan.

## The plan as a graph: certainty and cost

**The mathematics.** Each relationship $e$ gets a certainty from its rule, and a cost:

$$
w(e) =
\begin{cases}
1.0 & \text{R0, confirmed}\\
0.9 & \text{any rule, counted and holds}\\
0.8 & \text{R1}\\
0.6 & \text{R2}\\
0.5 & \text{R3, R4 and the rest}
\end{cases}
\qquad\qquad c(e) = \frac{1}{w(e)} .
\tag{12}
$$

A count can raise a link to 0.9 but never lower a declared one.

**In code.** `fabric_backend/graphs.py`: `WEIGHTS`, `certainty`, `edges` (`"cost": round(1 / w, 4)`).

**How Krusgraph uses it.** `analyze_schema`, `join_path` and the semantic model draft read $w$ and $c$. On the shop
sample every link is R1: $w = 0.8$, $c = 1.25$.

## Join paths: join_path

**The mathematics.** On the undirected view of $G$, the shortest path minimises the number of joins, and the safest
path minimises the summed cost:

$$
P_{\text{short}} = \arg\min_{P : u \leadsto v} \lvert P \rvert,
\qquad
P_{\text{safe}} = \arg\min_{P : u \leadsto v} \sum_{e \in P} \frac{1}{w(e)} .
\tag{13}
$$

Breadth-first search gives the distances in $O(\lvert V \rvert + \lvert E \rvert)$, and a walk along them lists the
shortest paths (up to 50, of which the answer shows 5). Dijkstra's algorithm gives $P_{\text{safe}}$; because every
cost is positive, the first time a table is taken from the queue its distance is final. The implementation takes the
minimum of a set, $O(\lvert V \rvert^{2} + \lvert E \rvert)$, which is small for a schema.

**In code.** `fabric_backend/paths.py`: `_shortest` (the search) and `sql_for` (the SQL); `fabric_backend/graphs.py`:
`safest_path`:

```python
v = min(todo, key=lambda x: (dist[x], x))                 # the closest table not yet final
nd = dist[v] + e["cost"]
if nd < dist.get(w, math.inf) - 1e-12:
    dist[w] = nd
    prev[w] = (v, e)
```

**How Krusgraph uses it.** `join_path` answers with the path, the rule and certainty of each step and the T-SQL; the data
agent's instructions and the answer drafts reuse the same paths. On the shop sample from `order_items` to `customers`
there is one shortest path, `order_items → orders → customers`: 2 hops, cost $c(P) = 1.25 + 1.25 = 2.5$, and it is also the
safest:

```sql
SELECT TOP (100) t0.[order_id] AS [order_items_order_id], t0.[line_no] AS [order_items_line_no], t2.[customer_id], t2.[name], t2.[country]
FROM [shop].[order_items] AS t0
JOIN [shop].[orders] AS t1 ON t0.[order_id] = t1.[order_id]
JOIN [shop].[customers] AS t2 ON t1.[customer_id] = t2.[customer_id]
```

**What it does not tell you.** A path is a way to join; the answer marks a path that goes up to a shared row and down
again (fan-out), which joins rows that only share that row.

## Roles, centrality and subject areas: analyze_schema

**The mathematics.** Three measures on $G$ with $n = \lvert V \rvert$.

Betweenness (Brandes' algorithm, undirected, unweighted), with $\sigma_{st}$ the number of shortest paths from $s$ to
$t$ and $\sigma_{st}(v)$ those through $v$:

$$
C_B(v) = \frac{1}{(n-1)(n-2)} \sum_{s \neq v \neq t} \frac{\sigma_{st}(v)}{\sigma_{st}} .
\tag{14}
$$

The sum runs over ordered pairs, so each pair is counted twice and the factor is $(n-1)(n-2)$ rather than half of it:
$C_B(v) \in [0, 1]$. Running time $O(\lvert V \rvert \cdot \lvert E \rvert)$.

PageRank by power iteration on the directed graph (a reference is a vote for its target), damping $\delta = 0.85$,
100 rounds, the rank of tables without references out spread evenly:

$$
\operatorname{PR}_{k+1}(v) = \frac{1-\delta}{n} + \frac{\delta}{n} \sum_{u : \deg^{+}(u) = 0} \operatorname{PR}_k(u)
+ \delta \sum_{u \to v} \frac{\operatorname{PR}_k(u)}{\deg^{+}(u)} .
\tag{15}
$$

Subject areas by label propagation: every table starts with its own label and takes, table by table in sorted order,
the label with the largest summed certainty among its neighbours (ties: the smallest label), until nothing changes or
after 50 rounds:

$$
\ell(v) \leftarrow \arg\max_{\lambda} \sum_{(v, u) \in E,\ \ell(u) = \lambda} w(v, u) .
$$

The roles follow from the degrees and the share $\mu$ of a table's other columns that are numbers or dates: no edges is
isolated; a junction key (K4), or two references out with nothing in and no column of its own, is a bridge;
$\deg^{-} = 0$ with $\deg^{+} \ge 2$ (or $\deg^{+} \ge 1$ and $\mu \ge 0.5$) is a fact; $\deg^{-} \ge 1$,
$\deg^{+} \le 1$ and $\mu < 0.3$ is a dimension; a header that a fact points at, with references out and
$\mu \ge 0.3$, is a fact too.

**In code.** `fabric_backend/graphs.py`: `betweenness`, `pagerank`, `communities`, `roles`, `analyze`.

**How Krusgraph uses it.** `analyze_schema` lists the roles with the numbers behind each, the ten most central tables
and the areas; the ontology and the semantic model drafts read the roles. On the shop sample `customers` has the
highest PageRank (0.3267) and `customers` and `orders` the highest betweenness (0.6). The roles are 3 fact tables
(`order_items`, `orders`, `audit_log`) and 4 dimensions, and all 7 tables fall into one area, named after `customers`.

**What it does not tell you.** Roles and areas describe the shape of the references, not the business meaning; the
numbers are in the answer so a person can disagree.

## Active and inactive relationships

**The mathematics.** A semantic model allows one active filter path between two tables (Learn: "There can only be one
active filter propagation path between two model tables",
[Model relationships in Power BI Desktop](https://learn.microsoft.com/power-bi/transform-model/desktop-relationships-understand)).
In graph terms, the active relationships must form a forest $F \subseteq E$ of the undirected graph: between two
tables of a forest there is exactly one path. Krusgraph takes a maximum-weight spanning forest by Kruskal's algorithm,
the edges sorted by

$$
\bigl(-w(e),\ -\deg^{+}(\operatorname{source}(e)),\ \text{names}\bigr),
$$

adding an edge when its two ends are in different trees (union-find). Every edge left out closes exactly one cycle with
the forest, so

$$
\lvert E \setminus F \rvert = \lvert E \rvert - \lvert V \rvert + c(G)
\tag{16}
$$

edges are inactive, where $c(G)$ is the number of connected parts, and any two tables on such a cycle can be reached
two ways. With `validate_plan`'s counts the order is lexicographic in (declared or confirmed, counted with matches,
not counted), then the origin (pack before R1 before R2 before the rest), the shape and the share of matching rows; a
link counted with no match at all is never active. Kruskal takes $O(\lvert E \rvert \log \lvert E \rvert)$ steps.

**In code.** `fabric_backend/graphs.py`: `spanning_forest`, `counted_forest`, `ambiguity`;
`fabric_backend/semantic_model.py`: `active_set` writes `isActive: false` for the rest.

```python
for e in sorted(es, key=lambda e: (-e["certainty"], -out_deg[e["source"]], e["source"], e["target"], e["columns"])):
    a, b = find(e["source"]), find(e["target"])
    if a == b:
        inactive.append({**e, "why": why})                    # it would close a cycle
        continue
    parent[a] = b
    active.append(e)
```

**How Krusgraph uses it.** `semantic_model_draft` and `create_semantic_model` mark the inactive relationships with the
reason, and `analyze_schema` lists the cycles. The shop sample's 6 relationships on 7 tables have no cycle:
$\lvert E \rvert - \lvert V \rvert + c(G) = 6 - 7 + 1 = 0$. With `orders.ship_to_id → addresses` confirmed there are 7 relationships, and
$\lvert E \setminus F \rvert = 7 - 7 + 1 = 1$ is inactive: the confirmed link has $w = 1.0$ and is taken first, then the R1 links, and
`addresses.customer_id → customers` would close the cycle `addresses – orders – customers`, so it is inactive.

**What it does not tell you.** Which of two paths a report means is a business question; the forest picks by the
rules above and says which link it left inactive.

## Candidate links: suggest_relationships

**The mathematics.** For a column $c$ of table $A$ in no relationship and a table $B$ with a single key of a matching
type, the score without data is

$$
s = 3\,\eta + \tau + \gamma + 0.5\,[c \text{ has a reference suffix}] - \rho ,
\tag{17}
$$

with $\eta$ the name similarity (shared words, 0.7 for an abbreviation, 0.6 for a role word such as "ship to"),
$\tau$ the type similarity (1.0 the same type, 0.8 the same family), $\gamma$ the product of the certainties of two
links that would close a triangle, and $\rho$ the penalties (0.5 when a line or junction table already joins the two,
0.5 when $B$ looks like a fact table, 0.25 when $A$ already refers to $B$). The best candidates are then counted with
(7), and the count is added, damped by the number of distinct values $d$:

$$
s_{\text{final}} = s + 3\, \iota \, \min\!\Bigl(1, \frac{d}{10}\Bigr) .
\tag{18}
$$

**In code.** `fabric_backend/graphs.py`: `candidates` (17), `evidence_strength` and `suggest` (18), with
`EVIDENCE_WEIGHT = 3.0` and `EVIDENCE_DISTINCT = 10`.

**How Krusgraph uses it.** Nothing is applied: the answer carries a `confirmed` entry for the person to pass back. On
the shop sample, `orders.ship_to_id → addresses.address_id` scores $s = 3 \cdot 0.6 + 1.0 + 0.64 + 0.5 = 3.94$ (the triangle
`orders → customers ← addresses` has $\gamma = 0.8 \cdot 0.8 = 0.64$). All 60 rows match ($\iota = 1$, 15 distinct values), so
$s_{\text{final}} = 3.94 + 3 = 6.94$. The same column against `customers.customer_id` scores $s = 1.0 + 0.5 - 0.25 = 1.25$,
matches 35 of 60 rows ($\iota \approx 0.5833$) and ends at $s_{\text{final}} = 1.25 + 3 \cdot 0.5833 \approx 3.0$.

**What it does not tell you.** A value that exists in a key can exist there by chance; the score ranks, a person decides.

## Lineage and impact: lineage

**The mathematics.** Lineage is a bipartite graph between the source's tables $\mathcal{V}$ and the Fabric items
$\mathcal{O}$ that read them (APIs for GraphQL, semantic models, views, data agents), with an edge $(t, o)$ when $o$'s
definition names $t$. For a table $t$:

$$
\operatorname{impact}(t) = N(t) = \lbrace o \in \mathcal{O} : (t, o) \in E \rbrace,
\qquad
\operatorname{shared}(t) = \Bigl(\bigcup_{o \in N(t)} N(o)\Bigr) \setminus \lbrace t \rbrace,
\qquad
\operatorname{unused} = \lbrace t : N(t) = \varnothing \rbrace .
\tag{19}
$$

One pass over the edges: $O(\lvert E \rvert)$.

**In code.** `fabric_backend/lineage.py`: the readers `from_graphql_definition`, `from_tmdl_parts`, `from_view_rows`,
`from_data_agent_parts`, then `graph` (`used_by`, `unused_tables`) and `impact`.

**How Krusgraph uses it.** `lineage` lists the edges with how each was found (`certain: false` for a match by name
only), and `plan_drift` names the items a gone table or column reaches. In the recorded example of the tests, an API
reads `orders` and `customers` and a semantic model reads `orders`: $\operatorname{impact}(\texttt{orders})$ is the
API and the model, $\operatorname{shared}(\texttt{orders}) = \lbrace \texttt{customers} \rbrace$, and 5 of the 7 shop
tables are unused.

**What it does not tell you.** Only the items Krusgraph can read are in $\mathcal{O}$; an item it may not read is
listed under `skipped`, and a data agent's definition is matched as text.

## Drift: plan_drift, the drift monitor and compare_semantic_model

**The mathematics.** Drift is a comparison of two finite sets of the same kind of element. For the tables, the columns
and the relationships of an old definition $X$ and a new one $Y$:

$$
\text{added} = Y \setminus X, \qquad \text{removed} = X \setminus Y, \qquad
\text{changed} \iff X \,\triangle\, Y \neq \varnothing .
\tag{20}
$$

A relationship is compared by its shape, the tuple (source, source columns, target, target columns) in lower case,
so a renamed field with the same columns is recognised and its name kept. `compare_semantic_model` first maps each
model table to a source table, $\varphi : \text{model tables} \to V$, and compares the relationship sets after the map:
a plan relationship without a model counterpart is missing in the model; a model relationship on a column the plan
links elsewhere is contradicted. With hashing each comparison is $O(\lvert X \rvert + \lvert Y \rvert)$.

**In code.** `fabric_backend/drift.py`: `compare` (`plan_drift`), `drift.plan_snapshot` and `drift.snapshot_diff` (the drift
monitor); `fabric_backend/model_compare.py`: `map_tables`, `compare`:

```python
out["relationships_added"] = [nrels[k] for k in sorted(set(nrels) - set(orels))]
out["relationships_removed"] = [orels[k] for k in sorted(set(orels) - set(nrels))]
out["changed"] = any(out[k] for k in out if k not in ("first_run",))
```

**How Krusgraph uses it.** `plan_drift` says what a new `create_backend` would change on an existing API; the drift
monitor notebook compares tonight's snapshot with last night's; `compare_semantic_model` reads an existing model's TMDL.
On the shop sample, confirming `orders.ship_to_id → addresses` and taking a new snapshot gives exactly 1 relationship
added and nothing removed. The hand-written shop model in the tests has 5 relationships: 4 agree with the plan,
1 is contradicted (`products.category_id` pointed at `Customer`) and 1 plan relationship is missing in the model
(`products.category_id → categories.id`).

**What it does not tell you.** The comparison is of definitions, not of rows; a table whose rows changed and whose
columns did not shows no drift.

## Matching records across systems: match_records

**The mathematics.** Each side $X$ is a table with a key normalised by a named rule $\operatorname{N}_i$ (N1 trim and
upper case, N2 also without spaces, dashes, dots and slashes, N3 lower case, N4 telephone numbers). Let
$m_X(k)$ be the number of rows of side $X$ with normalised key $k$, and $U = \pi_k(A) \cup \pi_k(B)$ the distinct keys
of a pair. Every $k \in U$ falls into exactly one bucket:

$$
\begin{aligned}
\text{matched} &= \lbrace k : m_A(k) = 1 \wedge m_B(k) = 1 \rbrace,\\
\text{only in } A &= \lbrace k : m_A(k) = 1 \wedge m_B(k) = 0 \rbrace,\\
\text{only in } B &= \lbrace k : m_B(k) = 1 \wedge m_A(k) = 0 \rbrace,\\
\text{duplicated} &= \lbrace k : m_A(k) > 1 \vee m_B(k) > 1 \rbrace,
\end{aligned}
\tag{21}
$$

so $\lvert U \rvert = \lvert \text{matched} \rvert + \lvert \text{only in } A \rvert + \lvert \text{only in } B \rvert + \lvert \text{duplicated} \rvert$.
Conflicts are a subset of matched: the key matches and a compared column differs after N1. One grouped scan per side
and a join of the groups: $O(\lvert A \rvert + \lvert B \rvert)$.

**In code.** `fabric_backend/record_match.py`: `normal` (the rules), `pair_sql`:

```sql
SELECT COUNT_BIG(*) AS keys_total,
  SUM(CASE WHEN ga.n = 1 AND gb.n = 1 THEN 1 ELSE 0 END) AS matched,
  SUM(CASE WHEN ga.n = 1 AND gb.k IS NULL THEN 1 ELSE 0 END) AS only_in_a,
  SUM(CASE WHEN gb.n = 1 AND ga.k IS NULL THEN 1 ELSE 0 END) AS only_in_b,
  SUM(CASE WHEN ga.n > 1 OR gb.n > 1 THEN 1 ELSE 0 END) AS duplicated
FROM u LEFT JOIN ga ON ga.k = u.k LEFT JOIN gb ON gb.k = u.k
```

**How Krusgraph uses it.** `match_records` (behind the operator switch `KRUSGRAPH_MATCH_RECORDS`) counts the buckets per
pair and for all sides; nothing is merged. On the synthetic CRM and ERP sides with rule N2:
$\lvert U \rvert = 13 = 8 + 2 + 1 + 2$ keys (matched, only in CRM, only in ERP, duplicated), and 2 of the 8 matched keys differ on a
compared field.

**What it does not tell you.** Equal keys after a rule are equal strings, not the same customer by proof; two records
of one customer with different keys stay apart, and names are compared only for exact equality.
