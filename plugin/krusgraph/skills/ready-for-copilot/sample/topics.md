# Topic drafts for your semantic model

Drafts for a person to review. Krusgraph writes nothing to the model: you save a topic with Microsoft's context-authoring skill. Topics for semantic models are in preview at Microsoft.

## Topic: Which measure answers a how-much question

**Id:** which-measure-to-use

**Retrieval summary:** Use for how-much and how-many questions about order items, orders, audit log. Names the measure to use and what it adds up. Not for choosing a date.

**Keywords:** order items, quantity, orders, audit log, total, sum, how much, how many

**Body:**

### Use these measures

- What the rows of `order_items` amount to: `[Order amount]`. It is `order_items[quantity]` times `products[list_price]`, row by row.
- The total of `order_items[quantity]`: `[Total quantity]`, from the rows of `order_items`.
- How many rows `orders` has: `[Rows in orders]`.
- How many rows `order_items` has: `[Rows in order_items]`.
- How many rows `audit_log` has: `[Rows in audit_log]`.

### Know before you answer

- `[Order amount]` uses the price that stands in `products[list_price]` now. It is not read from an invoice.
- The plan found no currency column for `products[list_price]`. Give the number without a currency.

**Where each line comes from** (not part of the topic):

1. drafted model, measure Order amount; rule R1, order_items.product_id → products; counted: 134 of 134 rows with a value find their products row (100.0% match) (counted)
2. drafted model, measure Order amount: the price is read at query time (from the drafted model)
3. drafted model, measure Total quantity (from the drafted model)
4. drafted model, measure Rows in orders; key rule K2, orders.order_id; counted: 60 distinct in 60 rows, 0 empty (from the drafted model)
5. drafted model, measure Rows in order_items; key rule K5, order_items.order_id+line_no; counted: 134 distinct in 134 rows, 0 empty (from the drafted model)
6. drafted model, measure Rows in audit_log; the plan: no key (K3) (from the drafted model)
7. the plan's column names: none reads as a currency for this amount (from the plan, not counted)

## Topic: Totals that count the same row more than once

**Id:** totals-that-repeat-rows

**Retrieval summary:** Use when a total could be too high, or when a question combines products with its line rows. Not for a plain row count.

**Keywords:** list price, products, order items, too high, double, duplicate

**Body:**

### What repeats

- `products[list_price]` stands once per row of `products`. `order_items` has several rows for one of them, so adding it up over `order_items` counts it more than once.

### Use instead

- For an amount, use `[Order amount]`. Do not add up `products[list_price]`: it is a price for one unit.

**Where each line comes from** (not part of the topic):

1. rule R1, order_items.product_id → products; counted: 134 of 134 rows with a value find their products row (100.0% match); counted: 16.75 order_items rows per products row on average, at most 27 (counted)
2. drafted model, measure Order amount; a price by the column's name (from the drafted model)

## Topic: What one row stands for

**Id:** what-one-row-means

**Retrieval summary:** Use when a question counts things such as customers, categories, products, or asks what a row is. Not for amounts.

**Keywords:** orders, order items, customers, categories, products, addresses, count, how many, distinct, unique

**Body:**

### One row

- One row of `orders` is one value of `orders[order_id]`.
- One row of `order_items` is one combination of `order_items[order_id]` + `order_items[line_no]`.
- `audit_log` has no key in the plan. Count its rows as rows: the same record can stand on more than one.
- One row of `customers` is one value of `customers[customer_id]`.
- One row of `categories` is one value of `categories[id]`.
- One row of `products` is one value of `products[product_id]`.
- One row of `addresses` is one value of `addresses[address_id]`.

### Counting without repeats

- To count rows of `customers` that have rows in `orders`, count the distinct values of `orders[customer_id]`, not the rows of `orders`.
- To count rows of `products` that have rows in `order_items`, count the distinct values of `order_items[product_id]`, not the rows of `order_items`.

**Where each line comes from** (not part of the topic):

1. key rule K2, orders.order_id; counted: 60 distinct in 60 rows, 0 empty (counted)
2. key rule K5, order_items.order_id+line_no; counted: 134 distinct in 134 rows, 0 empty (counted)
3. the plan: no key (K3) (from the plan, not counted)
4. key rule K2, customers.customer_id; counted: 10 distinct in 10 rows, 0 empty (counted)
5. key rule K2, categories.id; counted: 3 distinct in 3 rows, 0 empty (counted)
6. key rule K2, products.product_id; counted: 8 distinct in 8 rows, 0 empty (counted)
7. key rule K2, addresses.address_id; counted: 17 distinct in 17 rows, 0 empty (counted)
8. rule R1, orders.customer_id → customers; counted: 60 of 60 rows with a value find their customers row (100.0% match) (counted)
9. rule R1, order_items.product_id → products; counted: 134 of 134 rows with a value find their products row (100.0% match) (counted)

## Topic: Which date answers a when question

**Id:** which-date-to-use

**Retrieval summary:** Use when a question names a period, a trend or a date. Says which date column filters which table. Not for how a total is added up.

**Keywords:** order date, when, month, year, period, trend

**Body:**

### Use this date

- `Calendar` filters `orders` by `orders[order_date]`. Use it for a question about when.
- Rows of `order_items` take their date from `orders`.

### Dates outside the calendar

- `audit_log[happened_at]` is not linked to `Calendar`. Filter on the column itself.

**Where each line comes from** (not part of the topic):

1. drafted model, active relationship orders.order_date → Calendar (from the drafted model)
2. rule R1, order_items.order_id → orders; counted: 134 of 134 rows with a value find their orders row (100.0% match) (counted)
3. drafted model: datetime with a time of day (from the drafted model)

## Topic: Fields without an agreed meaning

**Id:** fields-not-agreed

**Retrieval summary:** Use when a question depends on a field that nobody has explained yet, or on rows that have no match. Says what not to assume. Not for fields with a link in the model.

**Keywords:** ship to id, meaning, refers to

**Body:**

### Do not guess

- `orders[ship_to_id]` looks like a reference, but the plan has no link for it. Do not say what it refers to, and do not join on it.

**Where each line comes from** (not part of the topic):

1. the plan: no link; a candidate is addresses (from the plan, not counted)

## AI instructions, for every question

A topic is picked by relevance, so it can be missing from an answer. A rule that must hold for every question therefore stands in the AI instructions (Prep data for AI), and guidance about one subject stands in a topic.

- Use the model's measures for totals. Do not add up a column that has a measure.
- If a question depends on a field whose meaning is not given, say so and ask. Do not guess.
- If a question does not say which period, status or definition it means, ask before you answer.
- Do not list columns that identify a person unless the question needs them. This is a request to the assistant and protects nothing: access is set by the model's security.
- Say in every answer which measure, which date and which period you used.

## To decide, for the model's owner

Not part of any topic until somebody has answered.

- Is the price in `products[list_price]` good enough for past sales, or is there an invoiced amount to use?
- Which currency is `products[list_price]` in?
- Which columns tell one row of `audit_log` from another?
- What counts as one customer: one row of `customers`, or can several rows be the same one?
- What counts as one product: one row of `products`, or can several rows be the same one?
- Which period should a figure be compared with when the question does not say: the period before, or the same period last year?
- Does the year follow the calendar, or a fiscal year that starts in another month?
- Should a month or week that is not over yet be shown, left out or marked?
- Does `orders[ship_to_id]` refer to `addresses`?

## Left out

These columns look like personal data by name, so no topic names them.

- `addresses.city`
- `customers.name`

## Before you save

- Read every line against your own model. The names are those of the model Krusgraph drafts; a model you built by hand can use others.
- At the date read, an agent uses topics only for a person with the Contributor role or higher on the workspace. Microsoft calls this a known and temporary issue.
- Row-level and object-level security do not apply to Contributors, Members and Admins. So do not give report readers that role to make topics work: they would see all rows.
- The text of a topic is not filtered by the model's security. Put no secrets, personal data or row values in it.
- A saved topic does not show that an agent used it, and it does not make an answer right. Ask a few questions whose answers you know, and compare.

## What to paste

```text
Use the context-authoring skill to prepare topics for this semantic model: <paste the model's or report's URL>.
The drafts below are proposals, not approved rules.
1. Read the topics, AI instructions and verified answers the model already has, and tell me what overlaps or disagrees.
2. Check that every measure and column the drafts name is in the model and in its AI data schema. List those that are not.
3. Ask me the questions under "To decide", one at a time. A question I have not answered stays out of the topics.
4. Show me each topic in full: title, retrieval summary, keywords and body. Save a topic only after I approve it.
5. Read each saved topic back and show me what was saved.

<paste the drafts here>
```

Microsoft's pages, read 29 December 2026: <https://learn.microsoft.com/en-us/fabric/iq/semantic-models/topics>, <https://learn.microsoft.com/en-us/fabric/iq/semantic-models/context-for-ai-agents>, <https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-prepare-data-ai-instructions>, <https://github.com/microsoft/skills-for-fabric>

