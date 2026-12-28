---
name: Pipedrive
kind: crm
repo: PIPEDRIVE.md
options: No connector in Fabric (L); a notebook or tool over the API (I7); file export (I8)
keys: `organizations`, `deals`, `deal_products`, `products`: `id`; the product number is `code`
across: Shared customer, by name; products (switches)
switch: `KRUSGRAPH_SOURCE_CARDS2` (the card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products)
route: A notebook or tool over the API, or a file export
lands: tables in a lakehouse, named by whoever loads them
---
Pipedrive has no field for a company's organisation number. That decides how it meets your ERP: by name, for a person to review,
unless you made a custom field for the number, and then its column is named by a 40-character key.

#### The way into Fabric

- **No connector.** Pipedrive is in neither [Fabric's connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) nor [Power Query's list](https://learn.microsoft.com/en-us/power-query/connectors/).
- **[The REST API](https://www.npmjs.com/package/pipedrive)** (rule I7), read by a notebook in your own Fabric or by a data-movement tool you already have. The lists of
  API v2 take a time, to read what changed since.
- **The generic REST source** in Copy job and pipelines may do. Whether it fits Pipedrive's paging and sign-in was not read.
- **A file export** (I8) for a first try: put the files in a lakehouse's Files, or hand them to {{PRODUCT}}'s file path.

#### Keys to expect

- `organizations`, `deals`, `deal_products` and `products`: `id`, which is Pipedrive's own row id. A product's number is `code`.
- `deals.org_id` is the organisation and `deals.person_id` a person.
- `deal_products.deal_id` and `deal_products.product_id` are the deal and the product.
- **Two versions of the API, two sets of names.** An organisation of v2 has `website` and `is_deleted`, and no `people_count`.
  {{PRODUCT}} looks for the columns both have (`owner_id`, `add_time`, `update_time`, `visible_to`), so either landing is read.

#### What {{PRODUCT}} knows

**A source card**, behind `KRUSGRAPH_SOURCE_CARDS2`: the four objects, the route and the questions. `persons` is left out unless
you ask, since it is personal data. **A customer master** with `KRUSGRAPH_CARD_MASTERS` and **a product master** with
`KRUSGRAPH_CONCEPT_MASTERS`. There is no pack: the general rules find the links.

#### Traps

- **Archived deals are another list.** The list of deals gives those that are not archived. Won deals that were archived are
  missing from a history built on it: land both.
- **A deal has a value, its products have sums.** The two need not agree, and in a join the deal's `value` repeats on every line.
- **Tax can be inside a line's `sum`, on top or none** (`tax_method`), line by line.
- **The currency is per deal.** A sum of `value` over all deals adds kronor to euros.
- **`is_deleted` is a flag**, not a missing row.
- **A custom field's name is a 40-character key.** Land the list of fields next to the data to know which is which.

#### Data products

{{PRODUCT}} drafts [every item it builds](/docs/items) from the checked plan. What these tables carry: the pipeline, won and lost deals,
and the products sold on them.

With other systems, once a person has accepted the links:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: by name, for your review.
- **Products**, with `KRUSGRAPH_CONCEPT_MASTERS`: `products` by `code`.
- Next to an ERP, won deals and invoiced amounts are two measures and are never added.

#### A first step

Three organisations, four deals and five lines. Save the four files:

```csv data/organizations.csv
id,name
1,Alpha AB
2,Bravo AB
3,Charlie AB
```

```csv data/deals.csv
id,org_id,currency,status,value
101,1,SEK,won,10000
102,1,SEK,open,4000
103,2,EUR,won,5000
104,3,SEK,lost,3000
```

```csv data/deal_products.csv
id,deal_id,product_id,sum
1001,101,51,8000
1002,101,52,2000
1003,102,52,4000
1004,103,51,5000
1005,104,52,3000
```

```csv data/products.csv
id,name,code
51,Machine,M-1
52,Service hour,S-1
```

[Install the command](/local) and run:

```bash
krusgraph plan --folder data --human
```

```text
source: 4 table(s) from data (schema data, 4 tables)
PASSED: 4 of 4 keys unique, 3 of 3 relationships hold without orphans
  key deal_products(id): unique in all 5 rows
  key deals(id): unique in all 4 rows
  key organizations(id): unique in all 3 rows
  key products(id): unique in all 2 rows
  deal_products.deal_id -> deals: holds for all 5 rows with a value
  deal_products.product_id -> products: holds for all 5 rows with a value
  deals.org_id -> organizations: holds for all 4 rows with a value
Counts and verdicts only, never a row value. Read-only.
```

All three links hold. What the totals say is another matter:

| Question | Answer |
|---|---|
| Sum of `value` over all deals | 22,000: two currencies and three statuses, not a number to use |
| Won deals in SEK | 10,000 |
| The same after a join with the lines | 20,000 |

The rows are part of [the invented ones the tests run](https://github.com/Krusmaster/fabric-backend/blob/main/tests/fixtures/system_rows.py).

#### Not read, not tried

- Pipedrive's documentation site could not be opened: the sign-in and the limits were not read. Nor was whether the vendor has
  closed API v1 for these lists; its own client no longer has them.
- Not yet tried live: nothing from Pipedrive has been landed in Fabric.

#### Sources

- Pipedrive's own packages: [pipedrive](https://www.npmjs.com/package/pipedrive) 43.0.2 on npm (MIT), read 28 December 2026, and [its PHP client](https://github.com/pipedrive/client-php) for the names of
  API v1, read 27 December 2026. Names only.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) (page date 30 October 2026) and [Power Query's list of connectors](https://learn.microsoft.com/en-us/power-query/connectors/)
  (8 October 2026), read 28 December 2026.
- In the repository: [source cards 2](https://github.com/Krusmaster/fabric-backend/blob/main/docs/SOURCE-CARDS-2.md).
- {{PRODUCT}} is independent and not affiliated with Pipedrive.
