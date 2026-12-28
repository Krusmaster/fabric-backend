# Pipedrive

Written 28 December 2026 by round SYSPAGE2. One page of [the systems overview](../SYSTEMS.md); every system page has the same four parts. Krusgraph reads these tables when the data is in Fabric; it never connects to the system itself, and it is not affiliated with the system's vendor. A card or pack is not a connector.

**Category:** CRM. **Keys:** `organizations`, `deals`, `products`, `deal_products`: `id`; the product number is `code`. **Switch:** `KRUSGRAPH_SOURCE_CARDS2` (the source card), `KRUSGRAPH_CARD_MASTERS` (the match), `KRUSGRAPH_CONCEPT_MASTERS` (products).

**In depth:** [Source cards 2](../SOURCE-CARDS-2.md).

## What Krusgraph knows

A source card, no pack. It names `organizations`, `deals`, `deal_products` and `products`; `persons` is left out unless you ask, since it is personal data.

### Keys and links

| Table | Key | Points at |
|---|---|---|
| `organizations` | `id` (Pipedrive's own row id) | – |
| `deals` | `id` | `org_id` to `organizations`, `person_id` to a person |
| `deal_products` | `id` | `deal_id` to `deals`, `product_id` to `products` |
| `products` | `id`, number `code` | – |

### Two versions of the API, two sets of names

Pipedrive's own client lists organisations, deals, persons and products by API v2 only; older loads use v1. The names differ. A v2 organisation has no `people_count`, gives `open_deals_count` only on request, and has `website` and `is_deleted`, which v1's does not. Krusgraph takes the table as Pipedrive's by the columns both have (`owner_id`, `add_time`, `update_time`, `visible_to`), so either landing is read.

### Traps

- **Archived deals are another list.** The list of deals gives those that are not archived. Won deals that were archived are missing from a history built on that list: land both.
- **A deal has a value, its products have sums.** The two need not agree. In a join the deal's `value` repeats on every line.
- **Tax can be inside, on top of or none** in a line's `sum` (`tax_method`), line by line.
- **Currency is per deal.** A sum of `value` over all deals adds kronor to euros.
- **`status` tells open, won and lost apart**, and `is_deleted` is a flag, not a missing row.
- **A custom field's name is a 40-character key.** The organisation number is usually one of them, because Pipedrive has no field for it. Land the field list next to the data to know which.
- **No organisation number, so the match rests on the name.** That gives a proposal for you to review, never a link on its own.

### An example on invented rows

The rows are invented (`tests/fixtures/system_rows.py`) and run through the plan, the counts and the doubled totals in SQLite (`tests/test_syspage2_systems.py`), not in Fabric.

Three organisations, four deals, five lines. The plan finds all three links, one of them (`org_id`) by an abbreviation. The count says: 4 of 4 keys unique, 3 of 3 relationships hold without orphans. The doubled total check says that `deals.value` repeats: 1.25 lines per deal on average.

| Question | Answer |
|---|---|
| Sum of `value` over all deals | 22,000: two currencies and three statuses, not a number to use |
| Won deals in SEK | 10,000 |
| The same after a join with the lines | 20,000 |

### Not read and not tried

- Pipedrive's documentation site was not reachable: the sign-in and the limits are not read. Whether the vendor has closed API v1 for these lists is not read either; its client no longer has them.
- Nothing has been landed in Fabric. Not yet tried live.

### Where the names come from

Read on 28 December 2026 in Pipedrive's own package on npm, [pipedrive](https://www.npmjs.com/package/pipedrive) 43.0.2 (MIT, made from its API description); API v1's older names on 27 December 2026 in [its PHP client](https://github.com/pipedrive/client-php). Names only.

## Integration options

Grade L: read on Microsoft Learn; O: another public page (second hand where it is a search result); repo: Krusgraph's own code; –: no source, "not read". A route marked I1 to I8 is the one the source card proposes, first rule that fits wins ([INGEST-PLAN.md](../INGEST-PLAN.md#the-route-rules)).

| Option | What | Source | Grade | Read |
|---|---|---|---|---|
| Connector | Pipedrive is in neither Fabric's connector overview (page date 30 October 2026) nor Power Query's list (8 October 2026) | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| A notebook or tool over the REST API (I7) | a notebook in your Fabric, or a data-movement tool you already have (third party); API v2 lists take a time to read what changed since | [npmjs.com](https://www.npmjs.com/package/pipedrive) | O | 28 Dec 2026 |
| REST connector | Copy job and pipelines have a generic REST source; whether it fits Pipedrive's paging and sign-in is not read | [learn.microsoft.com](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview) | L | 28 Dec 2026 |
| File export (I8) | exported tables uploaded or put in a lakehouse's Files | Krusgraph's file path | repo | 28 Dec 2026 |

## Data products

From this system's tables alone, once the plan is checked: the API for GraphQL, the Power BI semantic model (Direct Lake) and report, the Fabric IQ ontology (preview), T-SQL views, the silver notebook, gold views, a pipeline, the data agent and a drift monitor. Each answers with a dry run first and is created only when you say yes ([Choose what to build](https://krusgraph.com/docs/items)).

With other systems:

- **The shared customer** (`customer_key` across systems, from the customer links a person accepts) ([MULTI-SYSTEM-DEMO.md](../MULTI-SYSTEM-DEMO.md)), with `KRUSGRAPH_CARD_MASTERS`: by name (rule M5), for your review
- **The shared product**, with `KRUSGRAPH_CONCEPT_MASTERS`: `products` by `code`
- Together with an ERP: won deals next to invoiced amounts, as two measures. They are never added

## Flow sketch

```mermaid
flowchart LR
  S["Pipedrive"] --> P["Notebook or tool over the API"]
  P --> L["OneLake: lakehouse or mirrored database"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```
