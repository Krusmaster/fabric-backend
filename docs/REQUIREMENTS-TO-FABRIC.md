# From business requirements to checked items in Microsoft Fabric

Written 19 November 2026 by round RQ1. This is a flow for the SAP order-to-cash demo (`fabric_backend/sap_demo.py`), used
together with Copilot Workspaces. You paste the list from the Workspace yourself. The click script is in
`docs/demo/REQUIREMENTS-DEMO.md`.

## The flow

1. **Collect requirements (Microsoft 365).** The business collects its requirements in a Copilot Workspace, for example
   revenue per customer and month, late deliveries and unpaid invoices. Copilot summarises them as a list. Krusgraph is
   not part of this step.
2. **Paste the list into Krusgraph.** Someone copies the list and pastes it into `requirements_draft` (in Claude:
   "Match these requirements to my SAP data" and the list). It is plain text, one requirement per line. Bullets,
   numbers, checkboxes and headings are dropped. Nothing is read from the Workspace.
3. **Krusgraph matches each requirement to checked data.** The matching uses rules only, with no AI. Each line gets
   an id (R1, R2 ...) and one of four states:

   | State | When | What the answer gives |
   | --- | --- | --- |
   | answerable now | Every table, column and join is in the plan. Every join was counted and held (no orphans), or none is needed. | A T-SQL query starting with `-- R1: ...`, the key check and the joins with their counts. |
   | answerable with a trap | It can be answered only by following a rule, which the answer states. Examples: a header amount that repeats on every line (`VBAK.NETWR` over `VBAP` rows), a join with rows that point at nothing, quantities in several units. | The query that follows the rule, and the trap in one sentence with its counts. |
   | missing data | A table or field the requirement needs is not in the plan. | The table or field named, with what it means and an alternative. Examples: `LIKP.WADAT_IST`, `BSID`, `VBAP.WAVWR`. |
   | unclear | The words do not decide. Examples: no measure, "sales" (invoiced or ordered?), "best" without a measure. | One question to answer before pasting the list again. |

   The answer then feeds the existing next steps. Each item carries its requirement ids:
   - `gold_views_draft` and `semantic_model_draft` get the tables the answerable requirements use (`tables=`);
   - `create_data_agent` gets the same list as `requirements=`. Each answerable requirement becomes an example query
     whose question is the requirement and whose query starts with its id. This sits next to the topics and
     templates of round DA2 (`docs/DATA-AGENT-TOPICS-TEMPLATES.md`).

   Every create is a dry run first. A person approves by reading the dry run and calling it again with
   `dry_run=false`.
4. **Ask the data agent (Microsoft 365).** The business asks the Fabric data agent in Microsoft 365 Copilot. Learn
   documents this through **Publish to Agent Store**, then chatting with the agent or `@`-mentioning it in Copilot
   Chat. Whether the agent can be used from inside the same Copilot Workspace is not documented (see below).

## What the rules are

The rules live in `fabric_backend/requirements_draft.py`, rule version `RQ1-1`. They use:

- **Word lists** (`SYNONYMS`), in English and Swedish. They map words to a measure: revenue, order value, number of
  orders, quantity, late deliveries, unpaid invoices or margin. They also map words to dimensions: customer (sold-to
  by default, or payer if the requirement says "payer"), material, country and sales organisation. Time grains are
  day, month or year; a week or quarter gets a question.
- **The SAP pack's table names** (`sap_pack.pack_table`, with or without a prefix such as `sap_vbrk`), plus a small
  field glossary (`FIELDS`).
- **validate_plan's counts**: key uniqueness, orphans per join, and lines per header for the amounts. These are the
  evidence. Without counts (`validate=false`) nothing is called checked.

The same list and the same plan give the same answer, byte for byte (`tests/golden/rq1_sap_demo.json`). Personal-data
columns are never used, so a customer is its number. The queries name columns only. No row value is read by the rules
or returned: the leak test compares every answer with the demo's rows.

On the synthetic SAP demo, the list in the click script gives one of each state:

| Id | Requirement | State | Why |
| --- | --- | --- | --- |
| R1 | Revenue per customer and month | answerable | `VBRK.NETWR` once per billing document, by sold-to party (`KUNAG`), billing month (`FKDAT`), client and currency. The `VBRK` key was counted unique. |
| R2 | Order value per material and month | trap | `VBAK.NETWR` repeats on every `VBAP` row (1.67 lines per order on average, up to 3), so the query sums `VBAP.NETWR`. One `VBAP` row points at no order and is left out. |
| R3 | Late deliveries per customer | missing | `LIKP.WADAT_IST` (actual goods issue date). `LIKP.ERDAT` is when the delivery was created, not when it left. |
| R4 | Unpaid invoices per customer | missing | `BSID` (open customer items), or `BSAD`/`BSEG.AUGDT`, or `ACDOCA`. Billing documents say what was invoiced, not what was paid. |
| R5 | Show our best customers | unclear | "Best or top by which measure ...? And over which period?" |

## General rules on any checked plan (round RQ2, 11 December 2026)

On a plan with no SAP order-to-cash table, `requirements_draft` uses general rules (rule version `RQ2-2`). They are
fixed rules, with no AI model:

- **Tables.** The words name the tables and columns, through the plan's own names and the inference's synonyms
  (the same lookups `answer_query_draft` uses: "customer" finds `customers`, "order date" finds `orders.order_date`).
  For an order value, the catalog data product its measure needs (`data_product_match`, for example sales order:
  `orders` and `order_items`) adds its tables. Revenue is invoiced, as on SAP: without an invoice table the
  requirement is missing, with the product named (rule `RQ-G0`).
- **The query.** `answer_query_draft` writes the T-SQL over the safest join path: a count (`RQ-G1`), a sum or a value
  (`RQ-G2`) or an average (`RQ-G3`), per the table or column after "per". A period (per day, month or year) groups by
  the date column the rules find on the tables, or one many-to-one step out (an order line's date is on its order);
  two date columns get a question. A week or quarter gets a question (`RQ-G5`).
- **A quantity is a sum, not a count (round FIX6, 29 December 2026).** "Quantity per product" adds up the quantity
  column (`RQ-G2`). The words are quantity, volume, units sold, pieces, kvantitet, volym, styck and antal sålda, a quantity
  column's own name (`order_qty`), and the Swedish "antal" with nothing to count after it ("antal per artikel"). "Number
  of orders", "number of order lines" and "antal order" stay a count. A column fits when it is numeric, is named as a
  quantity and sits in a table that reaches what the line is per by many-to-one links; a table named in the line narrows
  it to that table and the tables that point at it. When several columns fit, or none does, the answer asks and gives no
  query: with order lines and shipment lines, "quantity per product" asks which one, and "total order_lines quantity per
  product" answers it. A line that asks for a quantity and another measure asks for one measure per line. The words are
  English and Swedish, as in the rest of the tool. The rules are in `fabric_backend/quantity_reading.py`.
- **Evidence.** Each join and the key of the counted table carry validate_plan's counts, as for SAP. A value computed
  from quantity times a list price, or a join with rows that point at nothing, is a trap and says so.
- **Words no rule reads are named.** A fixed list (`UNREAD`): a budget or a target, an earlier period ("last year"),
  "why", a forecast, a change or trend, a share or ratio, a comparison, a date filter ("this year"). On the general
  rules also every word that no rule, table or column of the plan reads ("in Sweden"). Each one is a line
  `not read: ...` in the answer and in the card, and the requirement is unclear, without a query, so a query never
  answers a different question than the one asked. On SAP plans the fixed list applies too (rule `RQ-U8`).
- **Unchanged:** unpaid items, late deliveries and a margin have rules for SAP order to cash only; on other plans they
  stay missing with rule `RQ-X0`, the catalog product named and a `not read:` line.

On the synthetic shop (`fabric_backend/seed.py`), tested in `tests/test_rq2_requirements_general.py` with each query
run in SQLite and compared with the same numbers counted in Python:

| Requirement | State | Query |
| --- | --- | --- |
| Number of orders per customer | answerable (`RQ-G1`) | `COUNT_BIG(*)` over `orders` joined to `customers`, by `customer_id` (the name is personal data and left out) |
| Total quantity per product | answerable (`RQ-G2`) | `SUM(order_items.quantity)` by product |
| Quantity per product | answerable (`RQ-G2`) | the same query: a quantity is summed |
| Number of orders per month | answerable (`RQ-G1`) | the count grouped by the month of `orders.order_date` |
| Order value per customer | trap (`RQ-G2`) | quantity times `products.list_price`: a list price, not the price paid, said as the trap |
| Number of orders per customer vs budget | unclear | `not read: vs budget (no rule reads a budget ...)` |

## The source plan: which SAP objects a list needs (round IN2, 13 December 2026)

`requirements_draft` with `source_plan=true` adds a **source plan** to the answer: for the same pasted list, which source
objects the requirements need and whether each has landed. Experimental; unit-tested on synthetic data
(`examples/sap_demo36` and the synthetic shop). The same function is in the library:
`fabric_backend.source_plan.build(text, schema, plan)`; `source_plan.dumps(...)` writes it as a file with sorted keys, the
same bytes for the same list, pack and landed tables.

Per object (an SAP table such as `VBRK`):

- `needed_by`: the requirement ids that need it, and `for`: the SAP business rules (SR2 to SR4: `SR2 D1`, `SR3 F3`,
  `SR4 C1` ...) that read it. An object no requirement and no rule needs is not listed.
- `key`, `delta_columns` and `personal` from the SAP pack; `columns`: the columns the requirement's rule reads
  (`requirements_draft`'s word lists and field glossary, read without a plan); `rule_columns`: what a rule reads on
  top. Personal-data columns are listed so a landing can leave them out; none is proposed as needed (a customer is its
  number).
- `load`: a proposal, `initial_and_delta` where the pack names change-date columns, `initial` where it does not.
- `forms`: the table, and `cds`: the CDS views the SAP pack says read that table (its `corresponds_to`, released for
  SAP S/4HANA, for example `I_BillingDocument` for `VBRK`). Where the pack names none the object says
  `CDS view: not mapped`; no view name is written from memory, and view columns are not mapped to table columns.
- `role`: `required` (a requirement needs it) or `rules` (only an SR rule reads it: the dictionary tables `DD03L`,
  `DD08L`, `DD05S`, `DD04T`, `DD07T`, the customizing tables `TVAK`, `TVAKT`, `TVAP`, `TVAPT`, `TVKO`, and `BKPF`).
  Objects for rules are optional.
- `status`: `landed`, `partial` (with `missing_columns`) or `missing`, by the names of the tables in the source
  (`VBRK`, `sap_vbrk`, `P01_VBRK`); `missing_rule_columns` says which rule a missing column on a landed table stops.

Also: the requirements with their rule and the objects each needs, the SAP pack's relationships between the listed
objects (`links_expected`), counts, and questions. The variant (SAP ECC or SAP S/4HANA) is asked, never guessed, and so
is tables or CDS views. A requirement the rules cannot read gets its question and no objects. Without a workspace and
source the list is read alone and every object is `missing`. On a schema with no SAP table, the objects are the plan's
own tables the general rules use, all landed; what a requirement lacks is listed under `gaps`, never as an invented
table.

**The fulfilment check (round IN3, 13 December 2026).** With a source and `validate=true` (the default), the source
plan's `fulfilment` is filled in from what `plan_backend` and `validate_plan` see, counts only:

- per object: landed with its row count, partial (the missing columns), or missing; its key as counted (unique, NULLs,
  or how many rows repeat it); a name with a system prefix is said (`found as P01_vbrk`);
- per requirement: `ready` (every object it needs has landed with the columns its rule reads, has rows, and its key is
  unique), `blocked` with each gap named (`KNA1 has not landed`, `VBRK landed without FKDAT`, `KNA1 landed with 0
  rows`, `VBAK 2 row(s) repeat the key MANDT, VBELN`), `not_counted`, or `question`. Rows that point at nothing are a
  warning on the requirements that use that link;
- per SAP rule (`SR3 F3` and the others): `ready` or `blocked`, with the gap (`BKPF has not landed`);
- `landed_not_in_plan`: tables that landed but are not in the plan, so nothing arrives unasked.

With `validate=false` nothing is counted and `fulfilment` stays `{"checked": false}`.

**The landing drafts (round IN5, 13 December 2026).** Experimental, and nothing is built or run: the answer's
`landing_drafts` say how the customer could land the objects, as two drafts the customer reads, changes and runs in
their own tools with their own sign-in. Krusgraph does not log into SAP, SAP Datasphere, the storage account or any
extraction tool, and no draft has a field for a credential, only placeholders such as `<space>` and
`<adls_gen2_connection>` for the customer's own names. In the library: `fabric_backend.source_landing.drafts(plan)`,
`datasphere(plan)` and `table_list(plan)`; the same source plan gives the same drafts, byte for byte.

- **Adapter 1, `datasphere_replication_flow`:** a checklist and a command list for an SAP Datasphere replication flow
  from the SAP system to an ADLS Gen2 container, the container Fabric's SAP mirroring reads. Per object: the table (and
  the CDS views the SAP pack names for it), the load type (`Initial and Delta` where the pack names change-date
  columns, `Initial Only` where it does not or no key is proposed; never delta only), the key, the columns needed and
  the personal-data columns. The target settings the mirror reads: Parquet, delta grouping None, a folder of its own
  per data product. The commands are only the documented ones: `npm install -g @sap/datasphere-cli`,
  `datasphere login`, `datasphere objects replication-flows read` (an existing flow as a template),
  `datasphere objects replication-flows create --space <space> --technical-name <flow_technical_name> --file-path
  <definition_file> --no-deploy`, and `datasphere tasks replication-flows run` and `status`.
  **What is not documented, and so not written:** the JSON schema of a flow definition (SAP's page says to learn it by
  reading out an existing flow; no definition file is produced until a real one has been seen), a flag named dry run
  (`--no-deploy` saves and validates without deploying), and how a schedule is created from the command line. The
  draft says so under `not_documented`.
- **Adapter 2, `table_list`** (`krusgraph.table_list/1`): a list for any extraction tool, per table its `columns`, its
  `keyColumns` (what an open mirroring landing zone's `_metadata.json` holds), `delta_columns`, `rule_columns`, and
  `personal_columns` marked with their rule and never needed. A table without a proposed key says `full_load_only`; no
  key is guessed. The customer, or the tool's vendor, translates it into the tool's own configuration; no tool is
  named, and the customer checks that their tool's route of reading from SAP is allowed under SAP's terms of use.
  The keys are tested against the landing zone files of `fabric-backend sap-demo mirror` (round TB2): the same
  `keyColumns`, read back by `sap_mirror.read`.

Both drafts list the optional objects the SAP rules read (`BKPF`, `TVAK`, `TVAP`, the dictionary tables, and `VBFA`
when no requirement needs it) as `role: rules`, `optional: true`. Without a source every object of the list is in the
drafts. With a source, only what has not landed: missing, partial, or landed without the columns an SAP rule reads
(`left_out` names the rest); when the drafts do not fit next to the requirements in one answer, the answer names the
objects and the call without a source gives the full drafts. Not built: a flow definition file, the ADLS Gen2
shortcut and the Mirrored SAP item in Fabric, and reading the mirror's metadata. Krusgraph does not connect to SAP,
runs no flow and keeps no secret. Tested on synthetic data (`examples/sap_demo36` and TB2's landing files).

## What Microsoft Learn says (read 19 November 2026)

Only learn.microsoft.com and microsoft.com were read. No undocumented or private endpoint was called.

**(a) What Copilot Workspaces is**

- The name "Copilot Workspaces" does not appear on Learn. Learn's admin pages still say **Copilot Notebooks**.
- The rename appears in two blog posts on microsoft.com:
  - "Copilot at Microsoft Ignite" (17 November 2026,
    https://www.microsoft.com/en-us/copilot/blog/2026/11/17/copilot-at-microsoft-ignite-expanding-whats-possible-with-intelligence-built-for-work/):
    "As the evolution of Copilot Notebooks, it's where people and agents build on each other's work" and "Workspaces
    is now available in Frontier".
  - Tech Community, "What's New in Microsoft Copilot – October 2026" (date not shown): "Existing notebooks will
    become workspaces".
- A support article titled "Copilot Notebooks Is Now Copilot Workspaces" was seen as a search result.
- No Microsoft page found gives a GA date.
- **Licensing.** Learn's pages disagree:
  - "Copilot Notebooks requirements" (cpcn-requirements, ms.date 2026-05-14,
    https://learn.microsoft.com/en-us/microsoft-365/loop/cpcn-requirements) says both "Microsoft Copilot license" and
    "Users need the Microsoft Copilot or Copilot Chat license".
  - The Graph configuration page for Copilot resources (preview, ms.date 2026-11-05,
    https://learn.microsoft.com/en-us/graph/utcm-copilot-resources) says "Copilot Notebooks also require a Microsoft 365
    Copilot license".
  - Nothing on Learn covers Workspaces licensing.
- **Storage.** "Copilot Pages and Notebooks storage" (cpcn-storage, ms.date 2026-05-14, updated 2026-11-14,
  https://learn.microsoft.com/en-us/microsoft-365/loop/cpcn-storage) says "Pages and Notebooks are stored in OneDrive
  for Business". cpcn-requirements still names a SharePoint Embedded container.

**(b) Agents and MCP in a Workspace**

- Not documented on Learn: no page says a Notebook or a Workspace can attach a Fabric data agent, a declarative or
  Copilot Studio agent, or an MCP connector.
- The Ignite post says "people and agents" work together but names no agent type and no setup.
- The Microsoft 365 Copilot release notes (https://learn.microsoft.com/en-us/microsoft-365/copilot/release-notes,
  entry of 27 October 2026) mention custom MCP connectors deployed from the Microsoft 365 admin center. That is not
  tied to Notebooks or Workspaces.
- **Fabric data agents in Microsoft 365 Copilot.** "Consume a data agent from Microsoft Copilot" (ms.date
  2026-10-26, https://learn.microsoft.com/en-us/fabric/data-science/data-agent-microsoft-365-copilot):
  - It describes **Publish to Agent Store**, then chatting with the agent or using `@` to mention it from Copilot Chat.
  - Its prerequisites include an F2 or P1 capacity or higher, cross-geo AI settings, and a Microsoft Copilot licence
    or an Office 365 commercial subscription.
  - The page has no preview label. The concept page (ms.date 2026-05-11,
    https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent) says the data agent "is a generally
    available feature".
  - The Copilot Studio route is preview (https://learn.microsoft.com/en-us/fabric/data-science/data-agent-microsoft-copilot-studio,
    ms.date 2026-05-12).
- So step 4 is documented for Copilot Chat. Inside a Workspace it is not.

**(c) Reading a Workspace's content programmatically**

- Not documented on Learn: there is no Graph endpoint, SDK or export for a Notebook's or a Workspace's content as such.
- Learn documents file-level access to the storage ("Copilot Pages and Copilot Notebooks compliance summary",
  cpcn-compliance-summary, ms.date 2026-07-06,
  https://learn.microsoft.com/en-us/microsoft-365/loop/cpcn-compliance-summary):
  - Graph's `driveItem` content and format conversion, for third-party tools;
  - Purview eDiscovery export;
  - "Copilot Notebooks create and update `.pod` files". The `.pod` format itself is not documented.
- Krusgraph therefore reads nothing from the Workspace: the list is pasted. That is enough for the demo.

## What is not documented or not built

- The tests: unit tests and the golden run on the synthetic SAP demo in SQLite.

- Not documented on Learn (19 November 2026): the name Copilot Workspaces, its licensing and GA date, agents or MCP
  inside a Workspace, and an API for a Workspace's content.
- Not built:
  - `semantic_model_draft` does not take the requirement measures as input. They are listed in `feeds` to review.
  - `gold_views_draft` drafts the plan's views over the requirement tables, not one view per requirement.
  - Outside SAP order to cash, only the general rules apply (RQ2): no rule there for traps such as a header amount
    on lines, unpaid items, late deliveries or a margin.
  - The local stdio server does not have the tool.
