# Domains, data products and data contracts

`domain_draft` proposes how a schema could be cut into domains (domain-driven design), treats each domain as a candidate
data product, and writes one data contract per domain in the Open Data Contract Standard (ODCS) v3.2.0. It is a draft: it
reads metadata (and, with `check_rows=true`, runs validate_plan's counting queries) and changes nothing. Status: unit
tests on the shop schema, the synthetic SAP demo and the Salesforce + ERP example. A contract for the tables of a plan
that has been counted is [DATA-CONTRACT.md](DATA-CONTRACT.md), in version 3.1.0 of the standard.

On the website: [Domain-driven design for data](https://krusgraph.com/docs/concepts/domain-driven-design-for-data) runs an
example and says where the proposal is wrong or cannot know, [Data mesh on Microsoft
Fabric](https://krusgraph.com/docs/concepts/data-mesh-on-microsoft-fabric) says who owns the links between two domains,
[Data products](https://krusgraph.com/docs/concepts/data-products) shows a contract, and [Intent-driven
design](https://krusgraph.com/docs/concepts/intent-driven-design) starts from the question.

## What is proposed

- **Domains**: groups of tables with a key, each with a proposed name, the reason for the name and, per table, why it
  is in that domain (the strongest relationship inside it, or that it is part of a parent's aggregate).
- **Interfaces**: the relationships that cross from one domain to another. They are the boundaries between data
  products: the consuming domain holds the reference column, the providing domain owns the key.
- **Unassigned**: tables the engine will not guess about. A table without a key cannot carry a uniqueness promise in a
  contract, so it is listed with the domain it points at, to place by hand; a table linked to nothing, or a group
  smaller than two tables, is unassigned rather than a domain of one. A table between two domains that no rule can
  place is unassigned too, and asked about.
- **Questions**: for each such table, which tables it stands between and the domain each of them is in.
- **Contracts**: per domain an ODCS v3.2.0 YAML file built from the plan.

## How

1. **The graph** is the plan's tables and relationships. Each relationship is weighted by how sure the engine is of
   it: declared (R0), confirmed or from the SAP pack 1.0; R1 0.9; R2 and R3 0.8; R4 0.5; an extended join (a unique
   non-key column, a validity period) 0.6 or 0.4. With `check_rows=true` the counts are shown beside
   each relationship and change no weight, so a domain has the same tables, name and contract `id` before and after.
2. **Aggregates first**: a table whose key holds its reference to a parent (`order_items` → `orders`, VBAP → VBAK,
   MAKT → MARA) is kept with that parent, so a header and its lines never land in two domains. This follows Service
   Cutter's identity-and-lifecycle coupling criterion (https://github.com/ServiceCutter/ServiceCutter/wiki).
   **A table between several** (its key refers to more than one table) is kept with one of them by the first rule that
   decides, and the reason names the rule:
   1. one of them leads to the others: its reference has all their columns and more, or it points at them itself with
      the same columns (VBEP goes with VBAP, which leads to VBAK);
   2. the knowledge pack, or SAP's public table roles, puts the table in the same area as exactly one of them (KNB1 goes
      with KNA1: both are customer master);
   3. the table is named after exactly one of them, and its name holds no word of another.

   When none decides, the table goes where the others are if they are all in one domain. Otherwise it is left out, with a
   question. The order of the alphabet never decides.
3. **Communities** are found with a compact Leiden-style method (Traag, Waltman and van Eck 2019,
   https://arxiv.org/abs/1810.08473): local moving on modularity, a refinement that keeps every community connected
   (what Leiden adds over Louvain), aggregation, repeated until nothing moves. Nodes are visited in name order and ties
   go to the lower name, so the same schema always gives the same proposal. It is plain Python in
   `fabric_backend/domains.py`, with no dependency, so it also runs in the browser engine that /check loads. For SAP
   tables, a group that holds all of one process (finance: accounting and general ledger) and also tables of a role that
   is no part of it (the customer master, reached through the company code) is cut between the two.
4. **Names**: SAP tables the pack recognises are named by their part of order-to-cash (public SAP table roles: sales
   documents, deliveries, billing, customer master, material master, organisation; "order-to-cash" when a domain holds
   sales documents, deliveries and billing); since round SAPD1 also of procure-to-pay (purchasing, supplier invoices,
   supplier master; "procure-to-pay" for purchasing and supplier invoices together), finance (accounting, general
   ledger, controlling; "finance" for accounting and general ledger together) and pricing; otherwise the tables' common name prefix; otherwise the table the others
   point at most. Names are proposals to rename.

**Your own cut.** `domains` takes `{"sales": ["orders", "order_lines"], "stock": ["products"]}` instead of a proposal
(`fabric_backend/domain_cut.py`). Names and tables are kept as given, each domain gets its contract, and `cut` says what
is open: tables in no domain, names that are no table of the plan, tables named more than once (they stay in each), domains
without a table, and the links that cross between domains, counted per pair, with the rows that find nothing when
`check_rows=true`. Nothing is repaired or added.

What the three examples give (unit tests, `tests/test_domains.py`):

| Schema | Domains | Interfaces | Unassigned |
| --- | --- | --- | --- |
| shop | customers (customers, addresses, orders, order_items), products (products, categories) | order_items.product_id → products | audit_log (no key) |
| SAP demo | order-to-cash (VBAK, VBAP, VBEP, VBFA, LIKP, LIPS, VBRK, VBRP, MARA, MAKT, T001, TVKO), customer master (KNA1, KNVK, VBPA, ADRC, ADR6) | VBAK, VBRK, LIKP → KNA1; T001 → ADRC | none |
| Salesforce + ERP | Account (Account, Contact, Opportunity), sales_orders (customers, sales_orders, sales_order_lines) | none: the Account → customers link is only a suggestion until it is confirmed | none |

## The contract

Per table: its columns with logical and physical type, the key as `primaryKey`/`primaryKeyPosition` and
`required`. Then the checks as quality rules:

- unique key: `metric: duplicateValues`, `mustBe: 0`, `dimension: uniqueness`, the key's columns in
  `arguments.properties` (one or several);
- relationship: `relationships: [{type: foreignKey, from, to}]`;
- orphans: a `type: sql` rule counting rows whose reference finds no target, `mustBe: 0`, `dimension: consistency`;
- with `check_rows=true`, each rule carries validate_plan's verdict under `customProperties` (`lastCheck`).

Freshness is left as a commented `slaProperties` block naming a date column: the latency is for the data owner to
agree, so no value is assumed. dbt contracts were considered; on Fabric they enforce little beyond not_null, so ODCS is
the format, and `dbt_schema` stays for teams that test with dbt.

Example, the products domain of the shop schema (`domain_draft` on schema `shop` in `shop_lh`):

```yaml
# ODCS v3.2.0 draft from Krusgraph's plan: review before use. Nothing was created in Fabric.
apiVersion: v3.2.0
kind: DataContract
id: krusgraph-shop_lh-shop-products
name: products
version: "0.1.0"
status: draft
domain: products
dataProduct: products
description:
  purpose: "Proposed data product for the products domain of shop in shop_lh: products is the table the others in the domain point at most."
  usage: "Draft written by Krusgraph from the plan's keys and relationships; review before agreeing it. Provides keys to: customers."
schema:
  - name: categories
    physicalName: shop.categories
    physicalType: table
    logicalType: object
    description: "1 relationship(s) inside the domain; strongest: products.category_id → categories (R1, weight 0.9); key by rule K2"
    properties:
      - name: id
        physicalName: id
        logicalType: integer
        physicalType: int
        primaryKey: true
        primaryKeyPosition: 1
        required: true
      - name: name
        physicalName: name
        logicalType: string
        physicalType: string
    quality:
      - name: categories_key_unique
        description: "Key id (K2) has no duplicates"
        dimension: uniqueness
        type: library
        metric: duplicateValues
        mustBe: 0
        arguments:
          properties:
            - id
  - name: products
    physicalName: shop.products
    physicalType: table
    logicalType: object
    description: "1 relationship(s) inside the domain; strongest: products.category_id → categories (R1, weight 0.9); key by rule K2"
    properties:
      - name: product_id
        physicalName: product_id
        logicalType: integer
        physicalType: int
        primaryKey: true
        primaryKeyPosition: 1
        required: true
      - name: name
        physicalName: name
        logicalType: string
        physicalType: string
      - name: category_id
        physicalName: category_id
        logicalType: integer
        physicalType: int
    quality:
      - name: products_key_unique
        description: "Key product_id (K2) has no duplicates"
        dimension: uniqueness
        type: library
        metric: duplicateValues
        mustBe: 0
        arguments:
          properties:
            - product_id
      - name: products_category_id_no_orphans
        description: "Every products.category_id with a value finds a row in categories (R1)"
        dimension: consistency
        type: sql
        query: "SELECT COUNT(*) FROM [shop].[products] s WHERE (s.[category_id] IS NOT NULL) AND NOT EXISTS (SELECT 1 FROM [shop].[categories] t WHERE t.[id] = s.[category_id])"
        mustBe: 0
    relationships:
      - type: foreignKey
        from: products.category_id
        to: categories.id
```

## Known limits

Seen when the example on the website was run (round MESH1, `fabric_backend/mesh_pages.py`):

- **A table between two others** (`stock_levels`, whose key is a warehouse and a product) often fits no rule. Its place is
  then a question for a person.
- **One renamed key can move a boundary** elsewhere, because the split is made over the whole graph.
- **Moving one table** means giving the whole cut in `domains`; a table left out of it is in no domain.
- **The orphan rule names both tables in one schema.** When two domains keep their tables in different lakehouses, the
  consuming side needs the other table in its own, for example as a shortcut.

## Who creates the Fabric domains

Krusgraph proposes; it creates no Fabric domain. Fabric's domains API (`POST /v1/admin/domains`, generally available)
needs a Fabric administrator and the Tenant.ReadWrite.All permission, which this connector does not ask for. The
customer's Fabric admin creates the domains and assigns workspaces from the proposal.

## In the browser

`fabric_backend.domains.propose_from_check(result)` takes the result of /check's `browser_check.analyze` and returns the
same proposal, in the same engine zip /check already loads. The site does not call it yet.
