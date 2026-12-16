# Map-first or direct reading: characters per join question (round GRAPH1-M0)

Measured on **16 December 2026** (round GRAPH1-M0, phase 0). **No model was called.** The harness calls the hosted
MCP tools' own Python functions (`fabric_backend/server.py`) offline, against synthetic rows in an in-memory SQLite
database, and counts the characters of what the tools answer. `tests/test_graph1_m0_measure.py` runs it on the shop.

The question it answers: on our synthetic schemas, how much tool output does an agent have to read to answer "how
does table A connect to table B, on which columns?" when it reads the tables directly, and when it reads Krusgraph's
plan first ("map-first") and then asks `join_path`? Is there a schema size or a number of questions where the map
arm needs less text than the direct arm?

```bash
python examples/graph_map_measure/measure.py                  # all four schemas; writes results.json and results.csv
python examples/graph_map_measure/measure.py --schema shop    # one schema, printed as JSON, nothing written
```

## What it can show and what it cannot

**Can show:** how much text each arm takes on *our synthetic* schemas, per question and over a session of questions;
whether there is a schema size or a question count where the map arm is not larger than direct reading; and whether
`join_path`'s answer is the join in our hand-written answer key (a check of the rules, not of a model).

**Cannot show:** anything about customers' data; anything about Fabric's data agent, Copilot or any model (no model
was called, and an agent might read more or less than these arms assume); time or money; real schemas with messy
names, where the name rules find fewer links. The questions and the answer keys are our own, written by the same
project that wrote the tools, and the harness decides what each arm reads; a different choice gives different numbers.
It says nothing about figures published for map-first tools in other domains (source code): a different domain and a
different measurement.

## The data

| Schema | Tables | Where | Questions |
| --- | --- | --- | --- |
| shop | 7 | `fabric_backend/seed.py` (`platforms.local.sample_source`) | 12 |
| mill (the workshop) | 16 | `fabric_backend/mill.py` (`mill.source`) | 19 |
| sap | 17 | `fabric_backend/sap_demo.py` (`sap_demo.sqlite`, tables `sap_<name>`) | 20 |
| synth300 | 300 | `tests/test_compact_outputs.py::synth(300)`, copied as `measure.synth` (the test checks they agree) | 17 |

All rows are synthetic. synth300 has no rows of its own: the harness writes five rows per table (ids 1 to 5, so every
reference finds its row). Eight of its 300 tables draw the same reference column twice; SQLite cannot hold both, so the
second is left out.

## The answer keys

`questions_<schema>.json`: each question has a start table, an end table and the expected path, hop by hop, with the
column pairs. They were written by hand before the harness was run: for the shop, the mill and synth300 from the
column names (for synth300 from the generator's construction, where a column `<table>_id` refers to
`<table>.<table>_id`); for SAP from the SAP pack's relationship list (`fabric_backend/packs/sap/order_to_cash.json` and
`business_partner.json`, which cite SAP's public documentation), not from `plan_backend` or `join_path`. Because
`join_path` also reads the pack, a SAP match shows that the tools pass the pack through, not that the pack is right
about SAP. Where a question has two roles to one table (bill-to and ship-to, sold-to and payer, parent and component),
the question names the role.

`join_path` lists every equally short path (up to five) and a "safest" one. The harness records three comparisons:
the key is the first listed path, the key is among the listed paths, and the key is the safest path.

## The arms

- **Direct, path.** `list_tables` (`detail="auto"`) once. Then, per question, for each table on the answer key's path:
  its columns (`list_tables` with `tables=[...]`, only when the first answer gave column counts instead of columns,
  which `detail="auto"` does above 60 tables) and `sample_rows` (`n=10`, the tool's default). This is the least a
  reader needs who already knows which tables are on the path; finding the path is left to the reader.
- **Direct, all tables** (an upper bound). Every column of every table (`list_tables`, `detail="full"`, in as many
  `tables=[...]` calls as it takes for no answer to be cut) and `sample_rows` for every table, read once.
- **Map.** `plan_backend` (`detail="summary"`) once, then `join_path` per question. On synth300 the one-call summary is
  cut to fit the tool's answer limit (60 000 characters; "every list was cut to its first 403 items", so 403 of 806
  relationships); `map_with_untruncated_plan` counts the plan read in as many `tables=[...]` calls as it takes for none
  to be cut (two calls; a relationship between the two halves is in both answers, so this is an upper bound).

Each arm is counted per question as if the question were asked in a fresh session (the one-time reads included), and
cumulatively over all questions of one session, where a table already read is not read again.

**Tokens.** Two local approximations, neither a model's tokenizer: characters / 4 rounded up (as
`examples/agent_benchmark` uses) and "pieces", the number of matches of the regular expression `\w+|[^\w\s]`.
`results.json` has both; the tables below give characters.

## Results (16 December 2026)

One session, all questions, characters (chars/4 in brackets):

| Schema | Tables | Questions | Direct, path | Direct, all tables | Map | Map, uncut plan |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| shop | 7 | 12 | 9 065 (2 267) | 9 065 (2 267) | 45 595 (11 399) | same |
| mill | 16 | 19 | 36 574 (9 144) | 36 574 (9 144) | 79 765 (19 942) | same |
| sap | 17 | 20 | 24 634 (6 159) | 24 634 (6 159) | 80 203 (20 051) | same |
| synth300 | 300 | 17 | 45 730 (11 433) | 724 103 (181 026) | 102 075 (25 519) | 161 182 (40 296) |

On the three small schemas every table is on some question's path, so "direct, path" ends equal to "direct, all
tables".

One-time reads and the size of one `join_path` answer, characters:

| Schema | `list_tables` (auto) | Plan summary | `join_path`, min / mean / max |
| --- | ---: | ---: | ---: |
| shop | 1 171 | 14 001 | 2 047 / 2 633 / 4 084 |
| mill | 4 687 | 22 086 | 2 288 / 3 036 / 5 734 |
| sap | 6 282 | 30 546 | 1 110 / 2 483 / 4 455 |
| synth300 | 8 605 | 48 856 (cut) | 2 451 / 3 131 / 5 758 |

**Break-even.** Against direct reading along the path, the map arm is larger after every question in every schema,
both per fresh session and over one session; there is no break-even point within these questions. Against reading
all tables: on the shop and SAP the map is larger from the first question; on the mill it is not larger for questions
1 to 5 of 19 in one session (and per fresh session for every question); on synth300 it is not larger for all 17, both
with the cut plan and with the uncut one.

**`join_path` against the answer key:**

| Schema | First path is the key | Key among listed paths | Safest path is the key |
| --- | ---: | ---: | ---: |
| shop | 12 of 12 | 12 of 12 | 12 of 12 |
| mill | 16 of 19 | 19 of 19 | 16 of 19 |
| sap | 13 of 20 | 15 of 20 | 13 of 20 |
| synth300 | 17 of 17 | 17 of 17 | 17 of 17 |

Where the first path is not the key:

- **Two roles, the other one first** (the key is listed second): mill-04 (sales order to ship-to customer: bill-to
  first), mill-17 (delivery to ship-to customer: bill-to first), mill-19 (purchase order line to supplier: through the
  item's own supplier first), sap-10 and sap-18 (billing document to payer: sold-to `KUNAG` first). `join_path` says
  that the paths are equally short; it cannot know which role the question means.
- **No path, though the pack documents the link:** sap-12 (`KNA1.ADRNR` to `ADRC`), sap-13 (`ADR6` to `ADRC`), sap-20
  (`ADR6` to `KNA1` over `ADRC`) and sap-16 (`VBFA` to `VBAP`). These pack links carry a condition (the address valid
  today in the standard version; the document category in `VBFA`). The plan summary lists them under
  `extended_relationships`, but `join_path` does not walk them and answers that no chain connects the tables and that
  no column looks like a reference.
- **A different join:** sap-15 (`VBPA` to `VBAK`). The pack holds back `VBPA.VBELN -> VBAK` (a partner row can belong to
  an order, a delivery or a billing document; `not_applied`), so `join_path` returns a two-hop path through `KNA1` on
  the customer number, which joins a partner row to every order of that customer rather than to its own order.

## Where the map's characters go

From `results.json` (`plan_summary_parts_chars`, `join_path_parts_chars_all_questions`):

- In the plan summary, `data_products` is the largest part on the three small schemas (shop 10 658 of 14 001
  characters, mill 15 471 of 22 086, SAP 18 690 of 30 546). On synth300 the relationships and keys are.
- A `join_path` answer repeats its path under `safest` (with the SQL) when the shortest path is also the safest, and
  carries a `coverage` block of the whole plan each time; over the shop's 12 questions `paths` is 9 912 characters,
  `safest` 9 708 and `coverage` 8 820.

These are observations about the answers' current shape, not proposals; a change to them is a separate decision.

## Files

- `measure.py`: the harness.
- `questions_shop.json`, `questions_mill.json`, `questions_sap.json`, `questions_synth300.json`: questions and keys.
- `results.json`: every number above, per question (fresh session and cumulative, both token approximations, what
  `join_path` answered, the three comparisons). `results.csv`: one row per question.

The SAP plan's conditional address links carry the date of the run (`'20261216'`), so a re-run on another day changes
that text but not its length.
