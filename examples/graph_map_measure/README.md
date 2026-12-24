# Map-first or direct reading: characters per join question (round GRAPH1-M0)

Measured on **16 December 2026** (round GRAPH1-M0, phase 0), and measured again the same day after round JPATH1 changed
`join_path` and the plan summary (see "Round JPATH1: before and after" below; the numbers in this README are JPATH1's
unless a table says "before"). **No model was called.** The harness calls the hosted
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
the key is the first listed path, the key is among the listed paths, and the key is the safest path. Since JPATH1 a
question whose words name a role carries them in a `role` field (`bill-to`, `ship-to`, `component`, `shipped to`,
`ordered from`, `payer`: the question's own words, added in JPATH1; the keys are unchanged). The harness asks such a
question a second time with `join_path(role=...)` and records whether that answer's first path is the key
(`first_path_with_role`); the map arm counts only the call without `role`.

## The arms

- **Direct, path.** `list_tables` (`detail="auto"`) once. Then, per question, for each table on the answer key's path:
  its columns (`list_tables` with `tables=[...]`, only when the first answer gave column counts instead of columns,
  which `detail="auto"` does above 60 tables) and `sample_rows` (`n=10`, the tool's default). This is the least a
  reader needs who already knows which tables are on the path; finding the path is left to the reader.
- **Direct, all tables** (an upper bound). Every column of every table (`list_tables`, `detail="full"`, in as many
  `tables=[...]` calls as it takes for no answer to be cut) and `sample_rows` for every table, read once.
- **Map.** `plan_backend` (`detail="summary"`) once, then `join_path` per question. On synth300 the one-call summary is
  cut to fit the tool's answer limit (60 000 characters; "every list was cut to its first 559 items", so 559 of 806
  relationships; 403 before JPATH1); `map_with_untruncated_plan` counts the plan read in as many `tables=[...]` calls as it takes for none
  to be cut (two calls; a relationship between the two halves is in both answers, so this is an upper bound).

Each arm is counted per question as if the question were asked in a fresh session (the one-time reads included), and
cumulatively over all questions of one session, where a table already read is not read again.

**Tokens.** Two local approximations, neither a model's tokenizer: characters / 4 rounded up (as
`examples/agent_benchmark` uses) and "pieces", the number of matches of the regular expression `\w+|[^\w\s]`.
`results.json` has both; the tables below give characters.

## Results (16 December 2026, after JPATH1)

One session, all questions, characters (chars/4 in brackets):

| Schema | Tables | Questions | Direct, path | Direct, all tables | Map | Map, uncut plan |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| shop | 7 | 12 | 9 065 (2 267) | 9 065 (2 267) | 20 821 (5 206) | same |
| mill | 16 | 19 | 36 574 (9 144) | 36 574 (9 144) | 42 215 (10 554) | same |
| sap | 17 | 20 | 24 634 (6 159) | 24 634 (6 159) | 47 790 (11 948) | same |
| synth300 | 300 | 17 | 45 730 (11 433) | 724 103 (181 026) | 91 746 (22 937) | 142 941 (35 736) |

On the three small schemas every table is on some question's path, so "direct, path" ends equal to "direct, all
tables".

One-time reads and the size of one `join_path` answer, characters:

| Schema | `list_tables` (auto) | Plan summary | `join_path`, min / mean / max |
| --- | ---: | ---: | ---: |
| shop | 1 171 | 3 986 | 1 042 / 1 403 / 2 299 |
| mill | 4 687 | 7 272 | 1 071 / 1 839 / 4 591 |
| sap | 6 282 | 12 287 | 1 157 / 1 775 / 3 486 |
| synth300 | 8 605 | 59 996 (cut) | 1 268 / 1 868 / 4 730 |

**Break-even.** Against direct reading along the path, over one session: on the shop, SAP and synth300 the map arm is
still larger after every question. On the mill it is not larger at 14 of 19 questions (larger at mill-01, mill-04,
mill-05, mill-18 and mill-19; it ends larger, 42 215 against 36 574, because the last questions read no new table in
the direct arm). Per fresh session it is not larger on the shop for 2 of 12 questions and on the mill for 8 of 19,
never on SAP or synth300. Against reading all tables, over one session: not larger on the shop for questions 1 to 4 of
12, on the mill for 17 of 19, on SAP for questions 1 to 9 of 20, on synth300 for all 17 (with the cut plan and with
the uncut one); per fresh session not larger for every question of every schema.

**`join_path` against the answer key:**

| Schema | First path is the key | Key among listed paths | Safest path is the key | First path is the key, with `role` where the question names one |
| --- | ---: | ---: | ---: | ---: |
| shop | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| mill | 16 of 19 | 19 of 19 | 16 of 19 | 19 of 19 |
| sap | 18 of 20 | 20 of 20 | 17 of 20 | 20 of 20 |
| synth300 | 17 of 17 | 17 of 17 | 17 of 17 | 17 of 17 |

Where the first path (without `role`) is not the key:

- **Two roles, equally short** (the key is listed second): mill-04, mill-17, mill-19, sap-10 and sap-18. Since JPATH1
  the answer says so at the top (`choose`: each path in one line with its columns and, for SAP, the pack's role, and
  that the order is by name, not by meaning), and with the question's role words as `role` the first path is the key
  in all five. mill-03, mill-13, mill-18, s300-13 and s300-17 also say `choose`; there the first path happens to be
  the key.
- sap-15 (`VBPA` to `VBAK`) counts as a match: its first path is the link the pack holds back, marked `held_back` with
  the pack's caveat (only partner rows of sales documents find a `VBAK` row). The path through `KNA1` is no longer
  offered; it is named under `not_offered` as a fan-out. sap-15 has no safest path, so the safest column has one match
  fewer on SAP than the first column.
- sap-12, sap-13, sap-16 and sap-20 match through the pack's conditional links, marked `conditional` with their
  condition, which is also in the SQL's `ON`.

## Where the map's characters go

From `results.json` (`plan_summary_parts_chars`, `join_path_parts_chars_all_questions`):

- In the plan summary, `data_products` is now names and counts (shop 1 127 characters, mill 1 457, SAP 1 477; before
  JPATH1 10 658, 15 471 and 18 690); `detail="full"` and `validate_plan` keep the processes' questions and each table's
  role, confidence and evidence. On synth300 the relationships and keys fill the answer up to its limit.
- In a `join_path` answer, `paths` is the largest part. `safest` is a reference to the first path when it is the same
  path, and `coverage` speaks of the two tables and the links on the listed paths (over the shop's 12 questions:
  `paths` 10 096 characters, `coverage` 3 733, `safest` 912; before JPATH1 9 912, 8 820 and 9 708).

## Round JPATH1: before and after

Characters of the map arm over one session, and first paths that are the key (without `role`):

| Schema | Map, before | Map, after | Plan summary, before → after | First path is the key, before → after |
| --- | ---: | ---: | ---: | ---: |
| shop | 45 595 | 20 821 | 14 001 → 3 986 | 12 → 12 of 12 |
| mill | 79 765 | 42 215 | 22 086 → 7 272 | 16 → 16 of 19 (19 with `role`) |
| sap | 80 203 | 47 790 | 30 546 → 12 287 | 13 → 18 of 20 (20 with `role`) |
| synth300 | 102 075 (uncut plan 161 182) | 91 746 (uncut plan 142 941) | 48 856 → 59 996, cut at 403 → 559 of 806 links | 17 → 17 of 17 |

The map is still larger than direct reading along the path over a whole session on all four schemas. What changed
in the tools: `join_path` walks conditional pack links, never offers the fan-out path where a held-back link is the
real one, says `choose` when equally short paths mean different things and takes `role`, and answers with `safest` as
a reference and a coverage of its own two tables; the plan summary carries `data_products` as names and counts, and an
answer cut to its limit keeps as many leading items as fit (the largest number, found by halving and then a binary
search) instead of the last halving that fit.

## Round GRAPH2a: join trees over three or more tables

`trees.py` asks the hosted `join_path` with `tables=[...]` (operator switch `KRUSGRAPH_JOIN_TREE=1`, which the script
sets for itself) over the same offline rows, 16 questions of three or four tables: 6 on the shop, 5 on the mill, 5 on
SAP. `questions_trees.json` holds, for each, the tree (its links from the many side to the one side, with the column
pairs), the grain and the tables where two links meet on their one side, written by hand before the script ran (for
SAP from the pack's relationship list and roles; where two links join the same two tables the question names the role).

| Compared with the key | Matches |
| --- | ---: |
| tree (every link and its columns) | 15 of 16 |
| grain | 15 of 16 |
| fan-out tables | 15 of 16 |

The one that differs is `shop-t03` ("by the cities of the customer's addresses"): with the rows read, the plan has
`orders.ship_to_id -> addresses` (R5), and the tree through it costs 4.5 against 5 through `customers`, so the answer is
the ship-to address. `shop-t06` asks for the ship-to city and matches. On `synth(300)`, 18 random sets of 3 to 8 tables
(seed 7), exact against approximate: the approximate tree cost more in 10 of 18, at most 1.2308 times the exact cost.
The method and the mathematics are in docs/INFERENCE.md, "More than two tables: the join tree".

```bash
python examples/graph_map_measure/trees.py                       # writes results_trees.json
python examples/graph_map_measure/trees.py --print --no-synth    # the questions only, printed
```

## Files

- `measure.py`: the harness.
- `questions_shop.json`, `questions_mill.json`, `questions_sap.json`, `questions_synth300.json`: questions and keys.
- `trees.py`, `questions_trees.json`, `results_trees.json`: the join trees of round GRAPH2a (the seconds in
  `results_trees.json` are of the machine that ran it).
- `results.json`: every number above, per question (fresh session and cumulative, both token approximations, what
  `join_path` answered, the comparisons, and `with_role` for the questions that name a role). The before numbers are
  in git: `git show 86cc7da3:examples/graph_map_measure/results.json`. `results.csv`: one row per question.

The SAP plan's conditional address links carry the date of the run (`'20261216'`), so a re-run on another day changes
that text but not its length.
