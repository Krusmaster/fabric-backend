# From 10 CSV files to a model you can ask: aid and child mortality in Fabric with Krusgraph

> **Draft (4 December 2026), not yet run in Fabric.** Every expected number on this page was **measured with the
> engine on a local copy; your numbers in Fabric may differ.** The engine in this repository was run as a library
> against SQLite on the same ten files, with `plan()` and `validate()` and the hosted tools' limits (see
> [How the expected numbers were measured](#how-the-expected-numbers-were-measured)). The screenshots are placeholders.
> This page is replaced by a run in Fabric before it is published.

Open statistics rarely come with declared keys. Gapminder's Systema Globalis is a good example: country tables, region
tables and one table per indicator, joined by codes that nothing in the column names explains. This tutorial loads ten
of its tables into a lakehouse, lets Krusgraph work out the keys and links from the rows, asks you to decide on the ones
the names cannot support, builds an API for GraphQL, a semantic model and a report from that plan, and ends with one
question:

*Which ten countries had the highest under-five mortality in 2021, and how much aid per person did they receive?*

The answer is a correlation between two series. It says nothing about what aid does; [the last section](#what-this-does-not-show)
says why.

## Who this is for

- People who work with data in Fabric (analysts, data engineers, BI developers) and have tables without declared keys.
- People who want to try Krusgraph on public data rather than on a made-up shop.

## What you need

- A Fabric workspace on a trial or F capacity, and the right to create a lakehouse and a notebook in it.
- Krusgraph connected in an MCP client and signed in with your own Microsoft account
  ([GETTING-STARTED.md](GETTING-STARTED.md)). Creating the semantic model and the report needs the permissions named
  there; without them the dry run still works.
- Basic familiarity with a lakehouse and a notebook. You write no code: you paste one cell and run it.
- Outbound access from the notebook to raw.githubusercontent.com.

## The data

[Gapminder Systema Globalis](https://github.com/open-numbers/ddf--gapminder--systema_globalis), version 2.3.2, at commit
`ee190605fdec9d1c35c38e18e869a400a5818fe6`. Ten of its files, loaded under short table names:

| Table | What it holds | Rows | Source of the values |
| --- | --- | ---: | --- |
| `country` | One row per country or territory, with its region and income group codes | 273 | Gapminder |
| `world_4region` | Four world regions | 4 | Gapminder |
| `world_6region` | Six world regions | 6 | Gapminder |
| `income_groups` | Four income groups | 4 | Gapminder |
| `un_sdg_region` | UN SDG regions | 8 | Gapminder |
| `un_sdg_ldc` | UN least developed countries, yes or no | 2 | Gapminder |
| `aid_per_person` | Aid received per person, current US dollars, by `geo` and `time` | 8 907 | World Development Indicators, World Bank |
| `aid_total` | Aid received in total, US dollars adjusted for inflation, by `geo` and `time` | 8 907 | World Development Indicators, World Bank |
| `u5mr` | Deaths before age five per 1 000 live births, by `geo` and `time` | 12 967 | UN IGME (childmortality.org) |
| `population` | Total population with projections, by `geo` and `time` | 22 064 | Gapminder |

53 142 rows in all. `geo` in the indicator tables holds the same codes as `country.country`, and `country.income_groups`
holds the codes of `income_groups.income_groups`. None of that is declared anywhere in the data.

**What was left out, and why.**

- Indicators whose source is the World Health Organization: WHO's data terms are non-commercial, and this tutorial is
  published by a company. That includes Gapminder's health spending series, and medical doctors per 1 000 people, which
  the World Bank publishes from WHO figures.
- Forest cover (FAOSTAT) and health aid given (OECD): their terms have not been read for this draft.
- The tag and concept tables, which describe Gapminder's catalogue rather than countries.
- Energy use and CO2 intensity: this tutorial is about aid and child health, and with them the plan needs more counting
  queries than one call of the hosted tools runs (see [Plan](#3-plan)).

## 1. Load the data into a lakehouse

1. In your workspace, create a lakehouse named `gapminder_demo`.
2. Create a notebook, attach it to `gapminder_demo`, paste the cell in
   [examples/gapminder/load_gapminder.py](../examples/gapminder/load_gapminder.py) and run it.
3. The cell prints the rows per table. Expected: the counts in the table above, **53 142** in total.

The cell reads the files from GitHub at the fixed commit, so every run loads the same rows. It changes only the table
names, `--` to `_` in column names (`is--country` becomes `is_country`) and empty values to NULL
([examples/gapminder/README.md](../examples/gapminder/README.md)).

> **TODO screenshot 1:** the lakehouse explorer with the ten tables.
>
> **TODO screenshot 2:** the notebook's output with the row counts.

## 2. Start

In a new chat, type `start Krusgraph`. Pick the workspace, the lakehouse `gapminder_demo` and its schema. The ten tables
should be listed. (`list_workspaces` and `list_sources` are the same steps as single tools.)

## 3. Plan

Ask for the plan (`plan_backend`). Nothing is created: the plan reads the table definitions and runs counting queries.

Expected (measured with the engine on a local copy; your numbers in Fabric may differ):

| | Expected |
| --- | --- |
| Keys from the names | 0 of 10 |
| Relationships from the names | 0 |
| Keys counted on the rows (rule K6) | 10 of 10: `country`, the five group tables on their own code column, and `geo` + `time` for the four indicator tables |
| Relationships applied (rule R6) | 5: `country` to `income_groups`, `un_sdg_ldc`, `un_sdg_region`, `world_4region` and `world_6region` |
| Proposed, not applied | 4: `geo` to `country.country` in `aid_per_person`, `aid_total`, `u5mr` and `population` |
| Counting queries | 56, under the hosted limit of 60 per call |

This is the point of the dataset. The names give nothing: no column is called `country_id`, and `geo` does not name the
table it points at. Every key and link comes from counting the rows, and each carries the rule that produced it
([INFERENCE.md](INFERENCE.md)). `country.world_4region` is linked at once because the column has the same name as the
key of `world_4region` and every value is found there. `u5mr.geo` is only proposed: every value is in `country.country`,
but the name gives no support, so you decide. The engine's own words for it:

> 199 of 199 value(s) of u5mr.geo are in country.country, but the name gives no support: confirm it to apply it

The hosted plan counts the distinct values of a column, the first 200 at most, so `population.geo` reads "200 of 200 of
the first 200 distinct values". The check in the next step counts every row.

> **TODO screenshot 3:** the plan: the keys with their rule, the five relationships and the list of proposed ones.

## 4. Check the plan against the rows

Ask to check the keys (`validate_plan`).

Expected (measured with the engine on a local copy; your numbers in Fabric may differ):
**10 of 10 keys unique, 5 of 5 relationships hold without orphans.**

The check also shows that many countries have no value in a group column. Of the 273 rows in `country`, 55 have no
income group (218 have one), 25 no UN SDG region, 24 no least-developed flag, 13 no six-region code and 2 no
four-region code. Most of them are territories and historical entities. That is a property of the data, not an error:
the relationships hold for every row that has a value.

> **TODO screenshot 4:** the check: 10 of 10 keys, the relationships without orphans.

## 5. Decide

Go through the four proposed relationships. Each one holds for every row (8 907 of 8 907 for `aid_per_person`, 12 967
of 12 967 for `u5mr`, 22 064 of 22 064 for `population`), so confirm all four: *confirm geo to country.country for
aid_per_person, aid_total, u5mr and population*.

Plan again with them confirmed. Expected (measured with the engine on a local copy; your numbers in Fabric may differ):

| | Expected |
| --- | --- |
| Keys | 10 of 10 |
| Relationships | 9: the 5 from rule R6 and the 4 you confirmed (rule "confirmed") |
| Proposed | 0 |
| Counting queries | 52 |
| Check (`validate_plan`) | 10 of 10 keys unique, 9 of 9 relationships hold without orphans |

Keep the decisions: `review_plan` writes the plan, your confirmations and the checks as one file for your own
repository.

> **TODO screenshot 5:** a proposed relationship with its count, and the confirmation.

## 6. Dry run

Ask Krusgraph to create the API for GraphQL (`create_backend`) without `dry_run=false`. The answer is a dry run: the
name of the item, the ten tables and the nine relationships it would hold. Nothing has been created yet. Do the same
for the semantic model (`create_semantic_model`) and the report (`create_report`), and read the names before you say
yes.

> **TODO screenshot 6:** the dry run with the names of what would be created.

## 7. Build

When the names are right, say yes. Krusgraph creates, in your workspace and with your permissions:

1. an API for GraphQL with the ten tables and the nine relationships;
2. a Power BI semantic model (Direct Lake) on the same tables and relationships;
3. a report on that model.

None of the tools deletes an item; an item of the same name is updated in place. Then ask Krusgraph to verify the
build (`verify_build`). It reads back what was created and compares it with the dry run, item by item: matches
the dry run, differs, or not checked with the reason.

> **TODO screenshot 7:** the semantic model's model view with the relationships drawn.

## 8. Ask

*Which ten countries had the highest under-five mortality in 2021, and how much aid per person did they receive?*

Ask it in the chat (`query_graphql` with your question, or a query written from the field names that
`describe_backend` gives), or build it in the report: a table with `country.name`, the under-five mortality and the aid
per person, each indicator table filtered on `time` = 2021.

Expected (measured with the engine on a local copy; your numbers in Fabric may differ):

| Country | Under-five deaths per 1 000 live births, 2021 | Aid received per person, current US dollars, 2021 |
| --- | ---: | ---: |
| Central African Republic | 122.6 | 129.2 |
| Niger | 120.6 | 73.7 |
| Somalia | 114.4 | 139.4 |
| Nigeria | 114.4 | 16.2 |
| Chad | 111.0 | 41.1 |
| Sierra Leone | 105.1 | 87.9 |
| Guinea | 103.2 | 43.3 |
| Mali | 100.0 | 64.3 |
| South Sudan | 98.7 | 195.2 |
| Benin | 85.5 | 63.5 |

For 2021, 199 countries have an under-five mortality value, 137 an aid value and 136 both.

A follow-up uses the relationships you confirmed in step 5, from the indicator tables through `country` to
`income_groups`: *the average under-five mortality and aid per person in 2021 by income group*. Expected, as plain
averages over the 136 countries with both values (not weighted by population):

| Income group | Countries | Under-five mortality, average | Aid per person, average |
| --- | ---: | ---: | ---: |
| Low income | 31 | 68.1 | 84.1 |
| Lower middle income | 47 | 36.7 | 137.9 |
| Upper middle income | 55 | 18.4 | 328.6 |
| High income | 3 | 16.2 | 956.0 |

In the semantic model, set the indicator columns to average rather than sum for this question.

> **TODO screenshot 8:** the report page or the GraphQL answer with the ten countries.

## What this does not show

**A correlation between aid and child mortality says nothing about what aid achieves.** Aid goes where needs are
greatest, so countries with high mortality can receive more aid, and many other things (conflict, income, health
systems, the size of the country) affect both. The table above describes two series side by side; it is not an
estimate of an effect, and it should not be read as one.

What was not done:

- The indicator tables were not merged into one long table, and there is no shared year table: each indicator table is
  filtered on its own `time` column. A date dimension would be the next step for a real model.
- No weighting by population and no handling of missing years.
- Gapminder's catalogue tables (concepts, tags) and the other indicators were not loaded (see [The data](#the-data)).
- No climate indicators. The World Bank's World Development Indicators as a second source are planned for a later
  version of this tutorial.

## How the expected numbers were measured

The ten files were read from the same commit into an in-memory SQLite database, with the same table names, column
names and types as the loading cell. The engine of this repository (commit `e27d77cb`) was then run as a library:
`plan()` with the hosted tools' settings (the first 200 distinct values and at most 20 queries for rule R5, at most 60
counting queries per call for rules K6 and R6), and `validate()` on that plan, then the same again with the four
proposed relationships confirmed. That is not a run in Fabric and not the hosted service. In Fabric the types come from
the Delta tables and the SQL analytics endpoint, and the hosted service also bounds the time a call may count, so the
numbers there can differ. Where they do, this page will give the numbers from Fabric.

## Attribution

Data: Gapminder Systema Globalis, version 2.3.2,
[github.com/open-numbers/ddf--gapminder--systema_globalis](https://github.com/open-numbers/ddf--gapminder--systema_globalis),
commit `ee190605fdec9d1c35c38e18e869a400a5818fe6`. Licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Free data from Gapminder.org.

Sources of the indicators, as Gapminder's concepts table gives them:

- Aid received per person (current US dollars), indicator DT.ODA.ODAT.PC.ZS, and aid received in total (US dollars
  adjusted for inflation), indicator DT.ODA.ODAT.KD: World Development Indicators, World Bank (CC BY 4.0).
- Under-five mortality: UN Inter-agency Group for Child Mortality Estimation (UN IGME),
  [childmortality.org](https://childmortality.org/).
- Total population with projections: Gapminder (gapm.io/dpop).
- Countries, regions and income groups: Gapminder.

The tables are loaded unchanged apart from the table names, `--` to `_` in column names and empty values as NULL.
**Neither Gapminder nor the World Bank has reviewed this tutorial.** Krusgraph is independent and not affiliated with
Gapminder, the World Bank, the United Nations or Microsoft.

## Before this page is published (TODO)

- [ ] Run steps 1 to 8 in Fabric and replace every expected number with the measured one; keep any difference as it is.
- [ ] Take the eight screenshots.
- [ ] The maintainer reads Gapminder's terms of use on gapminder.org and compares the attribution above with the
      wording Gapminder asks for.
- [ ] Read the terms on childmortality.org (UN IGME) and the World Bank's licence page for the two aid indicators,
      including the source note of those indicators (the aid figures are compiled by the OECD).
- [ ] Confirm from the World Bank's source note that medical doctors per 1 000 people comes from WHO data, as this
      draft assumes when it leaves it out.
