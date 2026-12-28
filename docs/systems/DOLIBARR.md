<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/dolibarr.md: edit that file -->
# Dolibarr

Dolibarr's invoice table holds drafts, pro forma invoices and replaced invoices beside the real ones, and a setting in the
installation decides whether a deposit invoice is revenue. Ask about that setting before anyone compares totals.

**Kind:** Business systems. **Keys:** `rowid` in every table; the number people know is `ref`, on third parties `code_client`. **Switch:** `KRUSGRAPH_SOURCE_CARDS3` (card and pack), `KRUSGRAPH_CARD_MASTERS` and `KRUSGRAPH_CONCEPT_MASTERS` (the match).

One page of [the systems overview](../SYSTEMS.md); the same page is on the site at [krusgraph.com/docs/systems/dolibarr](https://krusgraph.com/docs/systems/dolibarr).

## From the system to Fabric items

```mermaid
flowchart LR
  S["Dolibarr"] --> P["Copy job from Dolibarr's database"]
  P --> L["OneLake: tables in a lakehouse, with the prefix `llx_`"]
  L --> K["Krusgraph: plan, check, decisions"]
  K --> I["Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
```

## The way into Fabric

- **No connector.** Dolibarr is not in [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview). The database under it is.
- **Copy job** (rule I5) from MySQL or MariaDB: [Learn, MySQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview). Learn's pages disagree on incremental load: [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) lists it, the connector's
  own page says full load only. Try one table first.
- **Copy job from PostgreSQL**, where Dolibarr runs on that: full load, or incremental on `tms`: [Learn, PostgreSQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview).
- **Dolibarr's API** (I7), read by a notebook in your own Fabric or a tool you already have, where nobody can reach the database.

## Keys to expect

- Every table: `rowid`. The references say `fk_soc`, `fk_facture` or `fk_product`.
- `llx_facture.ref` and `llx_commande.ref` are the numbers people know, unique within `entity`, which is the company.
- `llx_societe` is customers, prospects and suppliers in one table: `code_client` and `code_fournisseur` are their numbers.
- `tva_intra` is the VAT number. What `idprof1` to `idprof6` hold depends on the country.

## What Krusgraph knows

Behind `KRUSGRAPH_SOURCE_CARDS3`:

- **A source card**: the tables, the ways in, the traps, and the question about deposits.
- **A pack** of 10 tables: keys, links, roles and personal columns. The name rules alone find no link here, because the key is
  called `rowid` and the reference `fk_soc`.
- **Suggested sums** without drafts, pro forma and replaced invoices, for one company at a time. Each says how it counts deposits.

## Traps

- **Deposit invoices (`type` 3) are revenue or only payments.** `FACTURE_DEPOSITS_ARE_JUST_PAYMENTS` decides. The suggested sum counts them,
  as Dolibarr does with the setting off, and says so. Where it is on, leave type 3 out: on the invented set 9,750 instead of 10,250.
- **Drafts, pro forma (`type` 4) and replaced invoices** (`close_code` is `replaced`) are rows too. A plain sum there gives 20,250.
- **A credit note (`type` 2) is negative already.** Do not turn it once more.
- **One payment can cover several invoices.** The share is `llx_paiement_facture.amount`; the payment's own amount joined to its
  invoices repeats.
- **Dolibarr's own statistics count drafts.** The suggested sum does not, so the two differ while drafts exist.

## Data products

Krusgraph drafts [every item it builds](https://krusgraph.com/docs/items) from the checked plan. What these tables carry: orders, invoices with their lines, products, and payments per invoice.

With other systems, once a person has accepted the links:

- **One customer**, with `KRUSGRAPH_CARD_MASTERS`: by VAT number. Names go to a person.
- **Products**, behind `KRUSGRAPH_CONCEPT_MASTERS`: `barcode` as GTIN, `ref` as product number.

## A first step

An invoice, a deposit and a draft, and a payment on an invoice that was never loaded. Save the three files:

`data/llx_societe.csv`:

```csv data/llx_societe.csv
rowid,nom,code_client,fournisseur,entity
1,Alpha AG,CU2611-00001,0,1
2,Bravo GmbH,CU2611-00002,0,1
```

`data/llx_facture.csv`:

```csv data/llx_facture.csv
rowid,ref,type,fk_soc,total_ht,fk_statut,close_code,entity
1,FA2611-0001,0,1,1000,2,,1
2,AC2611-0001,3,2,300,2,,1
3,(PROV3),0,2,5000,0,,1
```

`data/llx_paiement_facture.csv`:

```csv data/llx_paiement_facture.csv
rowid,fk_paiement,fk_facture,amount
1,11,1,1000
2,12,8,250
```

[Install the command](https://krusgraph.com/local) and run it with the switch on:

```bash
KRUSGRAPH_SOURCE_CARDS3=1 krusgraph plan --folder data --human
```

```text
source: 3 table(s) from data (schema data, 3 tables)
NEEDS A LOOK: 3 of 3 keys unique, 1 of 2 relationships hold without orphans
  key llx_facture(rowid): unique in all 3 rows
  key llx_paiement_facture(rowid): unique in all 2 rows
  key llx_societe(rowid): unique in all 2 rows
  llx_facture.fk_soc -> llx_societe: holds for all 3 rows with a value
  llx_paiement_facture.fk_facture -> llx_facture: 1 of 2 rows (50.0%) point at nothing
Counts and verdicts only, never a row value. Read-only.
```

The payment without an invoice is a gap in the load. The revenue here is 1,300 or 1,000: the deposit of 300 is what the setting
decides, and the draft is in neither.

## Not read, not tried

- The default prefix `llx_` is what the pack knows. An installation can have another; rename the tables at landing.
- Dolibarr's API documentation, modules outside the core and the lines of supplier invoices were not read.
- `ext_payment_id` can hold several ids in one text for a Stripe payment, so no link from it is proposed.
- Not yet tried live.

## Sources

- Dolibarr's source, 24.0.4, from [SourceForge](https://sourceforge.net/projects/dolibarr/files/) (GPL-3.0-or-later), read 28 December 2026. Facts were taken, no code.
- Microsoft Learn: [the connector overview](https://learn.microsoft.com/en-us/fabric/data-factory/connector-overview), [Learn, MySQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-mysql-database-overview), [Learn, Copy job connectors](https://learn.microsoft.com/en-us/fabric/data-factory/copy-job-connectors) and [Learn, PostgreSQL](https://learn.microsoft.com/en-us/fabric/data-factory/connector-postgresql-overview), read 28 December 2026.
- In the repository: [source cards 3](../SOURCE-CARDS-3.md), with the invented set, the answer key and the rules for the sums.
- Krusgraph is independent and not affiliated with Dolibarr.
