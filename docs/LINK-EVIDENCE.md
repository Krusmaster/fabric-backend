# How tables are used, as evidence for a link

Round EVID1, 1 January 2027. Behind the operator switch `KRUSGRAPH_LINK_EVIDENCE`, off by default. With it off,
every answer is the same as before, byte for byte.

![Names, use and rows lead to one trail per link, and a person decides](img/link-evidence.svg)

## The idea in plain words

Krusgraph proposes that two tables belong together from what they are called: `orders.customer_id` and a table named
`customers`. Then it counts in the rows whether that holds.

That works when the names are tidy. In a system nobody has described, they often are not. The order table says `deb`,
the customer table says `deb_no`, and no rule connects the two.

But somebody has usually connected them already: the person who wrote the reporting views. A view that says
"join `auftrag` to `debitor` where `deb` equals `deb_no`" is a statement, by someone who knew the system, that those two
columns belong together. With the switch on, Krusgraph reads those statements, counts each in the rows, and writes down
what it found and what it did not look at.

A view is evidence, not a verdict. People write wrong views. So a link read from a view is never accepted because a
view uses it: it is counted like every other candidate, and a person decides.

## What it looks at

- **The definitions of the views in the source Krusgraph is already connected to**, read with the sign-in of the
  person who asks. It is one read of the definitions per call. Nothing is created and no view is run.
- In each definition: which column of which table is set equal to which column of another, in `JOIN ... ON` and in
  `WHERE`. It follows short names for tables, named subqueries at the top of a statement, subqueries, a view that reads
  another view, keys of several columns, and tables in other schemas.
- It notes when the view compares the values through a conversion (a `CAST`, a trim) and when the join comes with an
  extra condition on one of the tables (`... AND codes.type = ...`). The name of the column in the condition is kept.
  The value it is compared with is not.

The definitions are treated as text from a stranger. They are parsed by Krusgraph's own reader, never sent anywhere to
run, and one call reads at most 400 views of at most 200 000 characters each, for at most five seconds. The answer
holds table, column and view names and line numbers. It never holds a literal, a comment or the text of a view.

## One trail per link

Every link gets the same five parts, whatever it was read from: names, a pack, a view, or the match between two systems.

| Part | What it answers |
| --- | --- |
| `question` | What is being asked, in one sentence |
| `speaks_for` | What was observed that supports the link |
| `speaks_against` | What was observed that speaks against it |
| `not_examined` | What was not looked at |
| `would_settle_it` | The one thing that would settle it |

There is also a `state`, one of seven fixed phrases such as "use and rows agree" or "use and rows disagree". There is
no percentage: a share of certainty would be made up.

An example from the invented company below. The invoice system stores the customer as `payer`, the ERP as `deb_no` with
leading zeros, and a view joins them through a conversion:

```json
{
  "link": "bill.invoice_head.payer -> erp.debitor.deb_no",
  "question": "Does payer in bill.invoice_head say which row of erp.debitor the row belongs to (through deb_no)?",
  "state": "use and rows agree after a conversion",
  "speaks_for": [
    "Used in 1 view: rpt.v_invoices (line 4).",
    "erp.debitor.deb_no is unique in all 60 rows.",
    "After the values are trimmed, upper case, leading zeros removed, all 250 rows find a row."
  ],
  "speaks_against": [
    "Counted in the rows: 250 of 250 rows of bill.invoice_head with a value in payer find no row in erp.debitor.",
    "The view compares the values through CAST; the count compares them as they are stored.",
    "The view rpt.v_invoice_customer joins the same two tables on other columns: bill.invoice_head.customer_id -> erp.debitor.deb_no; there 124 of 250 rows find nothing."
  ],
  "not_examined": [
    "Whether erp.debitor.deb_no is still unique once the leading zeros are removed.",
    "2 of 10 view(s) could not be read; they may join these tables (could_not_be_read names them).",
    "Only view definitions are read. Not read: query history, stored procedures, notebooks, reports, semantic models and the code of applications, so a join that only lives there is not seen."
  ],
  "would_settle_it": "Store bill.invoice_head.payer and erp.debitor.deb_no the same way in silver (without the leading zeros), or keep the view's conversion in the join; as stored, the link finds nothing."
}
```

### Use and rows disagree

When a view joins two tables and the rows do not support it, the trail says so first, and says which it is:

- **The view is wrong.** One view joins orders to the CRM's customers on `deb = kund_nr`; 300 of 300 rows find
  nothing. Another view joins the same column to the ERP's customers and every row finds one. Each trail names the
  other view.
- **Two views disagree.** Both are shown, each with its count.
- **The link only holds with a condition.** A table that holds several code lists in one is joined on the code and a
  condition on the list's type. Counted without the condition, the code repeats. The trail names the column of the
  condition and says the plan needs that list as a table of its own.
- **The values are stored differently.** As in the example above.

## Where it shows

No new tool, and no word changed in a tool's description.

- `suggest_relationships` gets a part `link_evidence`: how many views were found and read, which could not be read and
  why, the joins the plan already has, and the joins it does not have as candidates, each counted and each with a
  trail. A candidate carries the `confirmed` entry to pass to `plan_backend` only in the state "use and rows agree".
  The candidates read from names get a trail too when they were counted or when a view joins their tables.
- `validate_plan` gets a part `link_evidence` with a trail for each link of the plan, each candidate between two
  schemas and each same-record match between systems, and a list of the joins the views make that the plan does not
  have. In the short answer only the trails with something against them are shown.

The counting is the counting that was there: the key count for each side, the count of values that find a row, and
the recount after trimming and removing leading zeros. At most four statements per observed link, and at most 25
links counted per call.

## What it does not see

- **Anything that is not a view in the connected source.** Not query history, not stored procedures, notebooks,
  reports, semantic models or the code of applications. A join that only lives there is not seen.
- **Views that stayed in the old system.** If only the tables were landed in Fabric, there is nothing to read.
- **Templates.** Dbt model files with `{{ ... }}` are not rendered, so they are refused, not guessed. Relationships
  declared in dbt or TMDL files are read by another switch, `KRUSGRAPH_REPO_HINTS` ([SWITCHES.md](SWITCHES.md)).
- **What the reader does not follow:** `PIVOT`, `APPLY`, table functions, a join condition with `OR`, a join on a
  value computed from several columns or an aggregate, a name with three parts (it may be another database), views more than 32 deep. Each such view is
  counted and named under `could_not_be_read` or `partly_read`, with the reason and the line.
- **Definitions the sign-in may not read,** or that are encrypted. They are counted and named.
- **Whether a view is used.** A view nobody has opened for years counts like one read every morning.
- **Whether a join is right.** It sees that somebody relied on it. The rows and a person say whether it holds.

## An unknown system, step by step

For a system nobody has written a pack for.

1. An operator turns `KRUSGRAPH_LINK_EVIDENCE` on, first in a test installation.
2. Run `plan_backend` on the schema. For several systems landed in several schemas, name them together, as in
   `crm+erp+bill`.
3. Run `suggest_relationships`. Read the summary of `link_evidence` first: how many views were read and how many could
   not be. If it says no view was found, this switch has nothing to add for that source, and the candidates are the ones from names.
4. Take the candidates in the state "use and rows agree". Read the question of each to someone who knows the system.
   On a yes, pass its `confirmed` entry to `plan_backend`.
5. Take the ones that disagree. `speaks_against` says what was counted, and `would_settle_it` says what to ask or
   change. Do not accept these as they are.
6. Look at the views under `could_not_be_read`. Open them by hand: the joins in them are the ones Krusgraph missed.
7. Run `validate_plan`. Every link now has a trail. Start with the ones that have something against them.
8. For what no view joins: ask the people who use the system, and count the answer with `suggest_relationships`.

## Does it help? A comparison

The numbers are from `tests/test_evid1_link_evidence.py`, on invented rows in SQLite. Where this has been tried
outside that is in [LIVE-TEST.md](LIVE-TEST.md).

**An invented company built for this.** Three systems (a CRM with Swedish names, an ERP with German ones, an invoice
system with English ones), 11 tables, 12 true links written down beforehand, and 10 views with traps in them.

| | Switch off | Switch on |
| --- | --- | --- |
| True links in the plan or offered with the rows agreeing | 2 of 12 | 11 of 12 (2 in the plan, 8 where use and rows agree, 1 after a conversion) |
| The twelfth true link | not proposed | shown as "use and rows disagree", with the condition it needs |
| False candidates shown | 8, from names | the same 8, and 2 from the wrong views |
| False candidates with nothing said against them | 3 (every value finds a row) | 0: the 3 carry what a view or another table says against them, the 2 are marked "use and rows disagree" |
| Views read | none | 8 of 10; the other 2 named with the reason |

Read the second half with care: the switch removes no false candidate. It adds two, and marks them. What it changes is
that each comes with a reason.

**Three samples that were not built for this.**

| Sample | Switch off | Switch on |
| --- | --- | --- |
| The SAP-shaped sales sample with its two reporting views | 19 links from the pack, no candidate | 2 of 2 views read; the 1 join they make is already in the plan. Nothing new. |
| The shop sample with the views Krusgraph drafts for it | 7 links, no candidate | 2 of 2 views read; the 4 joins are already in the plan. Nothing new, and it could not be otherwise: the views were drafted from the plan. |
| Four systems side by side, no view | 9 links, 49 candidates from names | Nothing to read. The same 49 candidates, and the counted ones get a trail. |

So: where names already find the links, or where there is no view, the switch adds the trail and nothing else. It
helps where the names fail and somebody has written views. One invented company is not much to go on; the next thing
to learn is what it finds in a real source with views written by many hands.

## What a call costs

One read of the view definitions, and up to four counting statements for each observed link that the plan does not
have (37 on the invented company). With the switch on, `suggest_relationships` and `validate_plan` therefore make more
statements against the source than with it off.

## For the operator

- The switch: `KRUSGRAPH_LINK_EVIDENCE=1`. The row in [SWITCHES.md](SWITCHES.md) and in
  [OPERATIONS.md](OPERATIONS.md).
- The code: `fabric_backend/link_evidence.py`. It reads SQL with the reader of `sql_sums.py` and `query_check.py`
  and counts with `evidence.py` and `propose.py`. The invented company is `fabric_backend/link_evidence_demo.py`.
- It reads definitions through the same connection and sign-in as the rest of the call, and asks for no new
  permission.
