---
name: suggest-data-products
description: Proposes which data products can be built from the tables in a Fabric source, and what each one still lacks. Use when someone asks which data products, domains or shared datasets their tables could become - "what data products can we build", "suggest data products from this lakehouse", "how should we split this into domains", "vilka dataprodukter kan vi bygga", "ge förslag på dataprodukter", "welche Datenprodukte können wir bauen". Not for whether one question can be answered (what-can-i-answer) and not for explaining data mesh in general.
---

# What data products can we build?

Groups the tables into candidate data products, says what each could answer, and what is missing.

## Ground rules

Read `${CLAUDE_PLUGIN_ROOT}/reference/ground-rules.md` once per conversation if you can open it: errors, a paused
capacity, a failed sign-in, and how to report counts. The four that always hold:

- Read only, with the user's own sign-in. Create nothing without a dry run and then a yes that names the item.
- Show names and counts. Show row values only when the user asks for them.
- Say what was counted and what was not. A check that was not counted has no result: never call it fine.
- End with one clear answer in plain words and one next step, in the user's language.

## Steps

1. Ask for workspace, source and schema.
2. `validate_plan(workspace, source, schema)`: `data_products.processes` has what is `present`, `partial` and `missing` per
   business process, and the questions each can answer.
3. `domain_draft(workspace, source, schema, check_rows=true)`: groups of tables that belong together, what they exchange,
   and a draft data contract for each.
4. Only if the user wants the products described in the OneLake catalog:
   `publish_catalog(workspace, source, schema)`. This is a dry run and shows each card and what would be written.

## If a tool is not in your list

- Without `domain_draft`: use `validate_plan` alone and group by business process. Say that the draft contracts are left out.
- Without `publish_catalog` (the read-only address does not have it): describe the cards in words. Nothing else is lost.

## Stop and ask

Before `publish_catalog` with `dry_run=false`: show the cards, name each item whose description changes, and ask for a yes to
those names. An owner is a person the user names; never choose one.

## The answer

- At most five products, each with: a name, the tables, one question it answers now, and what is missing.
- Say that a grouping is a proposal by rules. Who owns a product is a decision for people.
- Start with the one that has the fewest gaps.

## Try it without Fabric

`start(sample=true, step="check")`: `found.data_products` says what the invented shop has and lacks per process.
