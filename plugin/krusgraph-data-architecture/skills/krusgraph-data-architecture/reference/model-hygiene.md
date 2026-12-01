# Model hygiene: unused measures and columns, and model size

A Power BI semantic model collects measures and columns nobody uses. This file says what "unused" means, what an
unused object costs, how to find and remove one safely, and when to clean a model that is built, or rebuilt, from a
plan of keys and links.

## Contents

- What "unused" means
- What an unused object costs
- Measure before removing
- Finding unused objects
- What not to remove
- How to remove safely
- Before or after building from a plan
- Sources

## What "unused" means

A measure or column is unused when nothing refers to it. "Nothing" is wider than the visuals of one report:

- **Inside the model:** other measures, calculated columns and calculated tables, relationships, sort-by columns,
  hierarchies, row-level security rules, calculation groups, field parameters, and the column an incremental refresh
  filters on.
- **In reports:** visuals, filters on visual, page and report level, conditional formatting, tooltips, drill-through
  fields and bookmarks, in every report that reads the model. A shared model can have many reports in several
  workspaces.
- **Outside reports:** Excel workbooks that analyse the model, paginated reports, other models built on top of it,
  scheduled queries, and AI agents or applications that query it.

Three rules follow:

- Unused in one report file is not unused. Look at every report on the model before anything is removed.
- Use is a chain. A measure used only by measures that are themselves unused is unused; a column used only by such a
  measure is unused. Work from the reports inwards.
- What cannot be seen cannot be ruled out. Queries from Excel, from code or from an agent leave no trace in a report
  file. Ask the model's owner who else reads it, and prefer hiding to deleting when that is unknown.

## What an unused object costs

- **A column in an import model** takes memory and refresh time whether it is used or not. Hiding a column changes
  nothing about its size; only removing it from the query that loads the table does.
- **Size follows the number of distinct values**, not only the number of rows. The columns that cost most are those
  where nearly every row has its own value: a timestamp to the second, a row id or GUID on a fact table, free text, a
  document number on the item rows. A status code with five values costs almost nothing.
- **A column of a Direct Lake table** that no query touches is not loaded into memory. It costs storage in the Delta
  table and room in the field list, not memory. Removing it from the model is a metadata change; removing it from the
  Delta table affects everything else that reads that table.
- **A measure** takes no room: it is a definition, worked out when asked for. Its cost is choice. Three measures named
  for the same thing make people, and agents that pick measures by name and description, choose the wrong one.
- **A hidden date table per date column.** With the automatic date/time option on, an import model keeps a hidden
  date table for every date column. On a model with many date columns that is a large share of its size. Use one date
  table of your own and turn the option off.

## Measure before removing

- Read the size per table and per column from the engine's own storage statistics, and sort by size. A few columns
  usually hold most of the model.
- Write down the row count of each table and the totals of the model's main measures before the change, and compare
  them after. A clean-up changes size and nothing else; a total that moves means a used object was removed.

## Finding unused objects

- **By hand,** for a small model: list the model's measures and columns, list the fields each report uses, and walk
  the dependencies between measures.
- **With a tool.** Measure Killer is one third-party tool for this: it analyses Power BI semantic models and reports
  for unused measures and columns. It is named here as an example only. Krusgraph has no partnership with it, does not
  endorse it and is not endorsed by it, and this skill's authors have not tested it. Read its own documentation for
  what it covers; a tool sees the reports and models it is pointed at, and the three rules above still apply to its
  result.
- Krusgraph does not read report usage. It cannot say which measures or columns of an existing model are unused.
- **Using such a list in a build.** Krusgraph can read a list of unused measures and columns, made by hand or
  exported from a tool, from the lakehouse's `Files/krusgraph/unused/`, and propose leaving those objects out of
  the semantic model, T-SQL views and gold views it builds from a plan. Keys and link columns are refused, and
  nothing is left out without a yes. The format and the steps: Krusgraph's `docs/MODEL-HYGIENE.md`
  (https://github.com/Krusmaster/fabric-backend/blob/main/docs/MODEL-HYGIENE.md).

## What not to remove

A column can be absent from every visual and still be needed:

- a key column that a relationship uses, on either side;
- a column another column is sorted by;
- a column a row-level security rule filters on;
- the date column of the date table, and the date an incremental refresh filters on;
- a combined key column written for a composite key (it exists only for the relationship);
- the business key kept next to a surrogate key, which lets a number be traced back to its source.

Hide these from report authors. Do not delete them.

## How to remove safely

1. Keep a copy that can be restored: the model as files under version control, or a saved copy of the file.
2. Remove measures first, from the outside in: those no report and no other measure uses, then the ones that were
   only used by those.
3. Then calculated columns and calculated tables nothing refers to any more.
4. Then source columns, in the query or table that feeds the model, so that they are not loaded at all. For a Direct
   Lake model, remove the column from the model; change the Delta table only when nothing else reads the column.
5. Refresh, compare the row counts and totals written down before, and open every report on the model.
6. When use from outside cannot be ruled out, hide for a period first and delete afterwards.

## Before or after building from a plan

A plan here is the checked list of keys, links and amount levels that a new model is built from (with Krusgraph:
`Krusgraph:plan_backend`, `Krusgraph:validate_plan`, then the semantic model draft). The order depends on what
happens to the model that exists today.

| Situation | Clean when | Why |
| --- | --- | --- |
| The old model is replaced by a model built from the plan | Take the inventory **before**; delete nothing in the old model | The list of measures and columns the reports really use is the requirement for the new model. Cleaning a model that is about to be retired is work thrown away, and its unused objects must simply not be carried over |
| The old model stays and is corrected from the plan (keys, relationships, amount levels) | **Before**, measures and plainly unused columns only | Fewer objects to check against the plan. Keep every key column until the plan's relationships are in place: a key no visual uses may be the one a corrected relationship needs |
| A new model is built from the plan, with no old model | **After** | There is nothing to clean first. A generated model holds what the plan found, not what people will use; remove or hide what stays unused once reports exist |
| Any of the above, and totals are in doubt | Fix the totals **first** | A doubled total comes from grain and joins, not from clutter. Removing objects from a model whose numbers are wrong hides the evidence |

After building from a plan:

- Compare the new model's totals with the old model's for the measures both have, at a grain where they should
  agree. A difference is a finding about grain or links, to explain before the old model is switched off.
- Move the reports to the new model, then run the unused check on the new model, not on the old one.
- Keep the old model, hidden or in a separate workspace, until the reports have been used for a period on the new one.

## Sources

Neither host could be opened from the writing session of 30 November 2026; these are cited from public knowledge and
from that day's web search results, and are unverified.

- Microsoft Learn, "Data reduction techniques for Import modeling":
  https://learn.microsoft.com/en-us/power-bi/guidance/import-modeling-data-reduction (remove unneeded columns, column
  cardinality and size, turning off automatic date/time).
- Microsoft Learn, "Auto date/time guidance in Power BI Desktop":
  https://learn.microsoft.com/en-us/power-bi/guidance/auto-date-time (a hidden date table per date column).
- Microsoft Learn, "How Direct Lake works": https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-how-it-works
  (columns are loaded when a query needs them).
- Measure Killer: https://www.measurekiller.com (its public descriptions, as a web search of that day returned
  them, call it an external tool for Microsoft Power BI that analyses reports and semantic models for unused measures
  and columns; the site itself was not opened, and nothing else about the tool is stated here).
