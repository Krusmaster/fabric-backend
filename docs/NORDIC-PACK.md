# Using the Nordic pack with Krusgraph

Round NP1, 30 November 2026. A practical guide for a company that runs one of the ERP systems common in the Nordic
countries and wants Krusgraph to map its tables in Microsoft Fabric. It says what exists today, what is only designed,
and what is not built, per system, and then walks through the steps from landed tables to created Fabric items.

Docs only. Nothing in this round changed code, deployed anything or called Fabric. Krusgraph is independent: it has no
partnership with Microsoft, Monitor ERP System AB, Fortnox, Visma or any other vendor, and the product names are used
only to say which systems the text is about.

## What "the Nordic pack" is today

There is no single pack called "Nordic". What exists is the following, and nothing more:

| Piece | What it is | Where | Status |
| --- | --- | --- | --- |
| The spike | Which Nordic ERP systems a pack could cover, ranked by what is publicly documented: Business Central, D365 Finance and SCM, Fortnox, Visma.net, Bexio; Monitor and the rest not publicly documented at field level | [NORDIC-PACK-SPIKE.md](NORDIC-PACK-SPIKE.md) (30 October 2026) | A written investigation; no code |
| Business Central | The `business_central` module of the `dynamics365` pack: 17 base application tables, their keys with the company, 28 relationships, the traps | `fabric_backend/packs/dynamics365/`, [DYNAMICS365.md](DYNAMICS365.md) (round PK2, 17 November 2026) | **Built.** Review status `proposed`; unit tests on synthetic data; never run against a real Business Central company's rows |
| Swedish and German business words | The synonym table of the name rules (`kund`/`kunder`, `artikel`, `faktura`, `leverantör`, `lager`, `kunde`, `rechnung` and more), used when a literal name finds nothing | `infer.py`, [INFERENCE.md](INFERENCE.md) | **Built.** Measured on hand-written synthetic schemas (`nordic_sv`, `nordic_de`) |
| A Nordic-ERP-like corpus | Short Swedish names (`kus`, `oh`, `orp`, `ftgnr`, `artnr`) with planted problems, to measure the rules | `tests/corpus/nordic_erp.json`, [SCORES.md](SCORES.md) | Synthetic, written for the corpus; **not any product's schema** |
| Getting data into Fabric (Connect) | The schema export, the file-export load notebook, the API notebook template, Copy job and mirroring set-up | [CONNECT-DESIGN.md](CONNECT-DESIGN.md) | The schema export parser and the file load notebook are **built, unit-tested only**; the API notebook template, Copy job and mirroring set-up are **designed, not built** |
| D365 Finance and SCM, Visma.net, Monitor packs | | | **Not built** (Fortnox: six tables behind an operator switch, see below) |
| Source cards | Per system: its objects and keys, how they reach Fabric, and which table is the customer master for the match across systems. Not a pack: it plans no links inside the system | D365 Finance and SCM and Fortnox: [INGEST-PLAN.md](INGEST-PLAN.md) (the match needs `KRUSGRAPH_CARD_MASTERS`). Visma.net, Visma Business and Spiris: [SOURCE-CARDS-2.md](SOURCE-CARDS-2.md) (`KRUSGRAPH_SOURCE_CARDS2`) | **Built**, unit-tested; not tried on a real system |

A pack is knowledge, not a connector ([PACKS.md](PACKS.md), "What a pack is, and is not"): it tells the engine what
landed tables mean; it never moves rows, holds no credentials and connects to nothing. Getting the rows into Fabric is
Fabric's job (mirroring, Copy job, a pipeline, a notebook), in your tenant, on your capacity.

What runs on any ERP's tables, with or without a pack: the general rules (keys K0–K5 and relationships R0–R4 from the names;
R5, K6 and R6 from the rows), the synonym table, and `validate_plan`'s counts on your rows. On the synthetic `nordic_erp` corpus the
name rules alone find none of its 8 keys and none of its 9 links; with the row profile they find 8 of 8 keys and 5 of 9
links, with no wrong ones, and propose 4 more without applying them (a customer number that matches only after leading
zeros are stripped, two salesperson links the names do not support, an order link with 3 orphan rows planted on
purpose). Those numbers are from SQLite on made-up rows ([SCORES.md](SCORES.md)); they show what the rules do on that
shape, not what they do on any real system.

## Per system

"Verified on Learn" means a Microsoft Learn page was opened and says it; the page and date are in the linked doc.
"Unverified" means no public page that says it was opened. Neither is a check against your rows: only `validate_plan`
on your tables is that.

### Business Central

| | |
| --- | --- |
| **How it lands in Fabric** | Four routes, each naming tables differently ([DYNAMICS365.md](DYNAMICS365.md), "How the data reaches Fabric"): Fabric mirroring (preview, Business Central online), a SQL database copy (on premises: `<company>$<table>$<app id>`, `Document No_`), bc2adls (archived and unsupported: `<Table>-<id>`, `$Company`), and the API v2.0 entities through the Power Query connector or Dataflow Gen2 (`salesOrders`, keyed by the SystemId GUID) |
| **What Krusgraph recognises** | The SQL copy and bc2adls names, with or without the company column. Keys: the company first, then `No.` for master data, `Document Type` + `No.` for Sales and Purchase Header, `+ Line No.` for their lines, `Entry No.` for every ledger. Links: lines to headers, documents to Customer, Vendor and Item, ledgers to their masters; the line's `No.` is an Item only where `Type` says so (filtered links) |
| **Traps it explains** | Every table is per company (a customer number repeats across companies); open documents of every kind share Sales Header, so `No.` is unique only per `Document Type`; a line's `No.` is an item only when `Type` says so; header amounts are FlowFields and do not reach the lake; one posted invoice appears in several ledgers (and G/L revenue is negative); joining a dimension set repeats the entry; the names depend on the route. The spike also lists `Amount` versus `Amount (LCY)` and `Code[20]` keys being text (leading zeros matter); those two are not traps of the pack |
| **Status** | Table numbers and fields **verified on Learn**; primary keys, FlowFields and enum values read in Microsoft's AL source, **not on Learn**. The names a Fabric **mirror** gives tables, columns and the company are **not documented** on the pages read, so the pack does not claim to read a mirror yet. The API v2.0 entities are **not described** by the pack. Pack review status `proposed`; nothing counted on a real company's rows |

### D365 Finance and Supply Chain Management

| | |
| --- | --- |
| **How it lands in Fabric** | Link to Microsoft Fabric (or Azure Synapse Link), Delta, entities prefixed `mserp_` (**verified on Learn**, `azure-synapse-link-select-fno-data`) |
| **What Krusgraph recognises** | No pack module. The general rules and the synonym table run on the tables; keys and links come from names and from your rows, each with its rule |
| **Traps to know** (from the spike, not in a pack) | `DataAreaId` + `Partition` belong in every key; joins on `RecId`; soft deletes with `IsDelete`; enums as integers with their names in `GlobalOptionsMetadata` |
| **Status** | Route **verified on Learn**; the pack is **not built**. The tables to start with (`CustTable`, `CustInvoiceJour`, `SalesTable`, `SalesLine`, `GeneralJournalAccountEntry` and others) are **Unverified**: no Learn page opened names them as such ([DYNAMICS365.md](DYNAMICS365.md), "Next") |

### Fortnox

| | |
| --- | --- |
| **How it lands in Fabric** | Only through its REST API (OpenAPI at api.fortnox.se/apidocs): a pipeline or notebook of your own, or the API notebook template once it exists (designed, [CONNECT-DESIGN.md](CONNECT-DESIGN.md) §1.3) |
| **What Krusgraph recognises** | No pack. The general rules on whatever the extract lands, and the source card ([INGEST-PLAN.md](INGEST-PLAN.md)) |
| **Traps to know** (from the spike) | One resource per document type; voucher numbers restart per financial year (the key is series + number + year); one company per token |
| **Status** | **Not built.** The spike read the public API description; a pack would describe API extracts, not database tables |

#### Suppliers, supplier invoices and payments (FNX2, behind `KRUSGRAPH_FORTNOX_PAYMENTS`)

Off by default; off, the card and every answer are as before. On, the Fortnox source card
(`fabric_backend/sources/fortnox.json`, as `ingest_plan.cards()` returns it; the file is unchanged) gets, from
`fabric_backend/fortnox_payments.py`:

| Object | Key | Links and references |
| --- | --- | --- |
| `suppliers` | `SupplierNumber` | covers `supplier`; M1 reads `OrganisationNumber` (and `VATNumber`) |
| `supplierinvoices` | `GivenNumber` (Fortnox's own number; `InvoiceNumber` is the supplier's) | `SupplierNumber` -> `suppliers`; `OCR` as payment reference |
| `invoicepayments` | `Number` | `InvoiceNumber` -> `invoices.DocumentNumber` (a whole number on the payment, text on the invoice) |
| `supplierinvoicepayments` | `Number` | no link: which supplier invoice number `InvoiceNumber` holds is **not read**; it is a question on the card |
| `invoices` (already on the card) | `DocumentNumber` | `CustomerNumber` -> `customers`; `OCR` as payment reference |

With the same switch, round E2E1 adds a small pack (`fabric_backend/gated_packs/fortnox/`): the keys of six Fortnox tables
and three links (supplier invoice to supplier, invoice payment to invoice, invoice to customer), so the plan names them
"Fortnox pack". The invoices become an order fact of the shared customer. The names have the same source as below.

**Where the names come from.** Fortnox's own hosts (api.fortnox.se, apps.fortnox.se, developer.fortnox.se,
www.fortnox.se) could not be reached from the round's session on 27 December 2026. The paths and field names were read
the same day in a public third-party copy of Fortnox's OpenAPI 3.0.3 document ("Fortnox API", `openapi.json`, 233
paths, sha256 `e1bd2ea80e50d5c7bb5c764f72e6198e5d516ea50de17f57bf7c50618df87188`), read 2026-12-27, not in Fortnox's
own copy. Every new fact on the
card is therefore marked unverified, and is to be read on api.fortnox.se/apidocs before anything is built on it. The
copy does not describe what a payment's `InvoiceNumber` holds; the link to the customer invoice is read from the list
filter "filter by invoice number" and the payment's `InvoiceOCR` and `InvoiceCustomerNumber` fields.

**The supplier master.** With `KRUSGRAPH_CONCEPT_MASTERS` on as well, Fortnox `suppliers` is a supplier master next to
M3 `CIDMAS`, SAP `LFA1` and Business Central `VENDOR` ([MULTI-SYSTEM-DEMO.md](MULTI-SYSTEM-DEMO.md)), with the same
rules and bar. With `KRUSGRAPH_ID_CHECKS` on too, M1 checks the organisation number's check digit first
([ID-CHECKS.md](ID-CHECKS.md)).

**The payment references (a seam, not a match).** `fortnox_payments.PAYMENT_REFERENCES` lists, per Fortnox table, the
columns that tie a document to a payment (the OCR, the document numbers, the payments' `InvoiceNumber` and
`InvoiceOCR`); `payment_references(schema)` says which have landed and `reference_sql(schema, dialect)` reads the
customer and supplier invoices' references in one statement (direction, table, document, invoice number, OCR, total,
as text). A bank-file round can match bank rows against these. Nothing here matches a bank row, checks an OCR check
digit or marks anything paid.

**The demo**, asked for by name: `multi_system_demo.tables(schemas=multi_system_demo.FORTNOX_PAYMENTS, payments=True)`.
The `fortnox` schema gets suppliers, invoices with an OCR, invoice payments and supplier invoices; a second Fortnox
company, `fortnox2` (one company per token, so one schema each), has six of the same suppliers under its own numbers.
The organisation numbers are invented (a 9999 series with a Luhn digit). The known answer
(`tests/test_fnx2_fortnox_payments.py`):

| Trap | What Krusgraph says |
| --- | --- |
| One supplier's organisation number keyed with a wrong check digit in `fortnox` | Without the check: 5 of 6 `fortnox2` suppliers found, the sixth only unmatched. With `KRUSGRAPH_ID_CHECKS`: the same 5, and "1 fortnox.suppliers value fails the organisation number's check digit: a finding, never a match" |
| A payment booked against invoice 1003 that was meant for 1004 | The link `invoicepayments` -> `invoices` holds for all 3 payments; the amount equals 1004's total, not 1003's. Only the bank file's OCR (1004's) can show which invoice was paid |

The demo notebook does not write these tables. Fortnox's API is not called by anything in Krusgraph: the way into
Fabric stays the card's route (a notebook or data-movement tool of the customer's own). Not yet tried live.

### Visma.net

| | |
| --- | --- |
| **How it lands in Fabric** | Through its API, by a pipeline or notebook of your own |
| **What Krusgraph recognises** | No pack. The general rules, and with `KRUSGRAPH_SOURCE_CARDS2` the source card ([SOURCE-CARDS-2.md](SOURCE-CARDS-2.md)) |
| **Status** | The pack is **not built**. The field pages answered 404 or 403 when the spike tried them; the card's names come from a third party's copy of the vendor's Swagger and are marked unverified |

### Monitor

| | |
| --- | --- |
| **How it lands in Fabric** | **Designed, not built**: the API notebook template, or a Copy job if direct database reads are allowed, or file exports with the load notebook (section "Monitor ERP customers" below) |
| **What Krusgraph recognises** | No pack. The general rules, the Swedish synonyms and the row profile on whatever lands; your declared keys from a schema export as `keys` and `confirmed` |
| **Status** | **Not built.** No public field reference was found. A pack can be built only from the sources listed below, and is blocked on open vendor questions |

## Step by step: from landed tables to created items

The same path for every system. It is the guided **Start Krusgraph** path ([START-KRUSGRAPH.md](START-KRUSGRAPH.md)):
type `start Krusgraph` in a new chat after connecting Krusgraph, and each answer holds one step. You can also call the
tools directly, in this order.

**0. Land the tables in Fabric.** With Fabric's own tools, as the section for your system says. Krusgraph reads what
has landed in a lakehouse, a warehouse or a mirrored database through its SQL analytics endpoint. If you cannot land
anything yet, `start` with `sample=true` shows the path on the synthetic shop sample.

1. **Workspace.** `list_workspaces` (reads).
2. **Source.** `list_sources`: the lakehouse, warehouse or mirrored database that holds the landed tables (reads).
3. **Schema.** `plan_backend` without a schema lists every schema with tables (reads).
4. **The map.** `plan_backend` proposes keys and relationships, each with the rule that produced it. On Business
   Central tables the rule reads `Dynamics 365 pack`, with the public source on each relationship; on other ERPs it is
   one of K0–K6, R0–R6, and a link found through the synonym table says so in its note. Ambiguous columns are listed, never
   guessed. If you know keys the names do not show (from a schema export, for example), pass them as `keys` and the
   links you are sure of as `confirmed`. Nothing is deployed.
5. **Check against the rows.** `validate_plan` counts duplicate and empty keys and references without a row, over
   whole tables, and returns counts only. A pack relationship is checked like any other: it is a sourced suggestion,
   not evidence. `suggest_relationships` proposes links the names miss, counted against the data.
6. **Decide.** `review_plan` with your decisions: accept or reject what needs a person. Keep the file it gives in your
   own repository; passed back later, it applies the decisions again and marks checks on changed tables stale.
7. **Doubled totals.** `validate_plan` with `fixes=true` names an amount that would be summed once per joined row (a
   Business Central customer ledger's `Sales (LCY)` over its detailed entries, for example).
8. **Dry run.** Each creating tool (`create_silver_notebook`, `create_gold_views`, `create_pipeline`,
   `create_semantic_model`, `create_backend`, `create_ontology`, `create_data_agent`; `create_report` once its model
   exists) answers with a dry run of the names it would create. Nothing changes.
9. **Create.** The same tools with `dry_run=false`, only for the names you confirmed after the dry run. None of them
   deletes an item. Some need a permission your administrator may not have granted; the answer says which.
10. **Read it back.** `verify_build` reads what was built and compares it with the dry run, by rules.

No step returns row values. `sample_rows` is not part of the path and masks columns that look like personal data.

## Monitor ERP customers

This section is for a company that runs Monitor ERP and wants its tables mapped. Read it as a plan, not as a feature
list: **nothing in it is built for Monitor today** except the general steps above, which run on whatever tables land.

### How the data gets to Fabric

[CONNECT-DESIGN.md](CONNECT-DESIGN.md) designs three routes. Which one fits is a question for the vendor and for your
licence, not for Krusgraph:

| Route | What it needs | State in Krusgraph |
| --- | --- | --- |
| **The API, through a notebook in your Fabric** (§1.3, build round C3) | API access under your Monitor licence. Krusgraph would write the notebook from a fixed template: it pages through each endpoint, writes `bronze.<entity>` Delta tables, keeps a watermark per entity in `krusgraph.connect_state`, retries with back-off, stops at a time limit, and reads the API key at run time from your Azure Key Vault with `notebookutils.credentials.getSecret`. The key is never in code and never reaches Krusgraph | **Designed, not built.** Which identity `getSecret` uses in a scheduled run is Unverified |
| **The database, through a Copy job and a gateway** (§1.2, build round C1) | Read access to the ERP's database, if you host it and your licence and support agreement allow direct reads; a login with `SELECT` only | **Designed, not built.** Whether direct reads are allowed, and which database engine and version, are Unverified |
| **File exports** (§1.4) | Files you can export from your ERP, uploaded to the lakehouse's `Files/connect/<table>/` | The load notebook is **built** (`fabric_backend/connect_files.py`; `python -m fabric_backend.connect_files FOLDER` writes it from the export files), unit-tested and run on a local Spark; **not run in Fabric**, and no tool or workload screen offers it yet. A rehearsal on synthetic exports, for your own tenant: [PILOT-REHEARSAL.md](PILOT-REHEARSAL.md) |

Whatever the route, the rows stay in your tenant and run on your capacity. Krusgraph reads names, types, counts,
statuses and times; never row values (§5).

### What the customer provides

- **A schema export**: table and column names, data types and declared keys. **No rows**, no sample values, no
  counts. For a SQL Server database the query is written (`fabric_backend/connect_export.py`, §1.5): it reads only
  `INFORMATION_SCHEMA` views, and the parser refuses a file with any other column or row kind. It is unit-tested and
  not run against a live SQL Server, and no hosted tool reads it yet; the CLI plans from a names-only columns export
  today (`krusgraph relationships --columns FILE`, [CLI.md](CLI.md)). If Monitor's data reaches you only through the
  API, the equivalent is the API's own description of its entities, shared as far as your licence allows.
- **Written permission** to use that export for building the pack, given before it is handed over.
- **A data processing agreement** for the pilot, based on [DPA-DRAFT.md](DPA-DRAFT.md), that names Connect, the schema
  export and that no rows reach Krusgraph, read by a lawyer for each side (§5). The public file is a draft, not legal
  text.

### What a Monitor pack is built from

Only these three sources (§3.3). A table, key or link without one of them is not in the pack:

1. **Monitor's own documentation**, as far as it is public, or given to the customer under their licence and shared
   with their permission.
2. **The customer's schema export**, as above.
3. **Checks on the customer's rows, run in the customer's Fabric**: key uniqueness and orphans, counts only
   (`validate_plan`, or the check notebook of `create_pipeline`).

Nothing is guessed and nothing is taken from memory. Every claim carries its source, as in the SAP and Dynamics 365
packs.

### When a rule is marked verified

A key or link is marked `verified` only after a check on real rows in the customer's own Fabric has confirmed it,
recorded with where and when, describing the system without naming the company (the way `sap-verify --write` records
it for SAP, [LIVE-TEST-SAP.md](LIVE-TEST-SAP.md)). Until then it is a candidate from a source.

A pack that rests on a customer's export is not `public-synthetic`, the only `sharing` value the manifest schema has
today. It needs a new value, and whether such a pack may be shipped to anyone else at all is **Unverified legally**: a
question for the customer and a lawyer. Until that is answered, nothing built from a customer's export goes into this
public repository.

### Open vendor questions

Monitor's integrations page, as recorded from the founder's note and **not opened** from the session that wrote
CONNECT-DESIGN, says integrations need the Full Access API, API licences and a partner API key (the vendor's term).
These questions are open and must be answered in writing before a pack or the API route is built:

- **Partner API key**: is it per integrator or per customer? Is one needed when the code runs in the customer's own
  Fabric under the customer's own key?
- **API licence**: what does it cost, what does it allow, and is it the customer's licence or the integrator's?
- **Rate limits**: how many calls, how fast, and is there a "changed since" filter for incremental loads?
- **Direct database reads**: does the licence or support agreement allow them, and on which engine and version?
- **Documentation**: is a field reference available to licensed customers, and may it be shared for building a pack?

Krusgraph claims no partnership with Monitor ERP System AB. Applying for any vendor key is a business decision for the
maintainer, not something this guide assumes.

## What to do next

- Business Central: use it now; check every pack key and link with `validate_plan` on your rows. Reports of a wrong
  relationship are welcome through the issue form **A wrong relationship** (no customer data).
- D365 Finance and SCM, Fortnox, Visma.net: the general rules run today; a pack waits for its sources to be read.
- Monitor: the steps above run on whatever you land; a pack waits for the vendor answers, the permission and the
  agreement.

## Sources

Everything here is taken from the repository's own documents, which name their sources and dates:
[NORDIC-PACK-SPIKE.md](NORDIC-PACK-SPIKE.md), [DYNAMICS365.md](DYNAMICS365.md), [CONNECT-DESIGN.md](CONNECT-DESIGN.md),
[PACKS.md](PACKS.md), [INFERENCE.md](INFERENCE.md), [SCORES.md](SCORES.md) and [START-KRUSGRAPH.md](START-KRUSGRAPH.md).
No page was opened for this guide and nothing was re-checked; no customer, figure or result is added here.
