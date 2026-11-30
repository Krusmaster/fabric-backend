# Agent benchmark: the same questions with and without Krusgraph's map (round MB1)

Designed and built on **29 November 2026** (round MB1). **Not run against a model yet.** Phase 1 is the design and a
harness that runs offline; nothing in this directory has called a paid model API, and no result below is a
measurement. `tests/test_mb1_agent_benchmark.py` checks the harness without a network.

Round SK3 (30 November 2026) added two arms for the data architecture skill and a coverage table that is read off
each arm's text by rules; see [The skill arms](#the-skill-arms-round-sk3). **No model has answered these questions
yet**, in any arm.

The question it is built to answer: does an AI agent that writes SQL answer business questions more often correctly,
with fewer calls and tokens, when it is given Krusgraph's checked plan of the tables (keys, grain, relationships with
their rules, join paths, the amounts that a join doubles) than when it is given the schema alone?

```bash
python examples/agent_benchmark/agent_benchmark.py --estimate             # context sizes and the cost of a full run
python examples/agent_benchmark/agent_benchmark.py --show-context B       # exactly what arm B's agent is told
python examples/agent_benchmark/agent_benchmark.py --model replay-gold    # the whole pipeline, scripted, offline
python examples/agent_benchmark/agent_benchmark.py --coverage             # what each arm's text holds, by rules; no model
# for real, once a key is in place (spends money):
pip install anthropic
ANTHROPIC_API_KEY=... python examples/agent_benchmark/agent_benchmark.py \
    --model claude-opus-5-5 --model claude-sonnet-5-5 --model claude-haiku-5-5 --repeats 3 --out runs/mb1
```

`--out` gets `results.json` (every record: model, arm, repeat, question, the SQL run, the answer, tokens, time) and
`report.md`. `runs/` is git-ignored; a run worth keeping is committed by hand with its date, as `examples/benchmark/` does.

## Data

The synthetic shop of `fabric_backend/seed.py` (seven tables, `seed.rows()`, the same rows every run) in schema `shop`,
and the doubled-total example `seed.AMOUNT_DEMO` (one order of 1 000 with two lines) in schema `amount_demo`, loaded into
an in-memory SQLite database that is read-only once loaded (`build_db`). No Fabric, no network.

The traps the shop holds without anyone planting them for this round:

- **No amount column.** An order line has a quantity; the price is `products.list_price`. "Sales amount" is
  quantity × list price over the lines (`amounts.order_amount_measures`).
- **Two roads to an address.** `orders.ship_to_id → addresses.address_id` (found by rule R5, by counting) is the ship-to
  address; `addresses.customer_id` gives every address of a customer, and 7 of 10 customers have two. Joining addresses on
  `customer_id` repeats each order once per address of its customer.
- **Same names.** `name` is a column of customers, categories and products; categories are keyed by `id`, not
  `category_id`.
- **Grain.** An order has one to three lines, so an average over lines is not an average order, and `COUNT(*)` over a
  join of lines is not a count of orders.
- **A list price over lines.** validate_plan reports `products.list_price` repeated over `order_items`.
- **The total that doubles** (`amount_demo`): `orders.order_amount` summed over the joined `order_lines`.
- **A table without a key**: `audit_log`.

## Questions

30 questions in `questions.json`, each with `gold_sql`, the gold answer it returns, the answer's shape (`number`,
`text` or `rows`) and the shape the agent is asked for. 13 also carry `trap_sql`, the plausible wrong query the question
is built around, and `trap_answer`, what it returns; the tests check that every trap gives a different, wrong answer.

| Kind | Questions | What goes wrong without the map |
| --- | --- | --- |
| `multi_hop` (two to four joins) | 12 | the right chain, e.g. order_items → products → categories and order_items → orders → addresses (q20) |
| `ambiguous_column` | 8 | `name`, `categories.id`, `ship_to_id` |
| `amount_definition` | 8 | the amount is quantity × list price |
| `fan_out` (a join repeats rows) | 6 | addresses on customer_id (q09, q10, q11, q25), COUNT(*) instead of COUNT(DISTINCT) (q12, q13) |
| `doubled_total` | 4 | header amount over lines (q16–q18 on amount_demo), list price over lines (q19) |
| `distinct_count` | 4 | counting lines instead of orders or customers |
| `grain` | 3 | averages over lines (q14, q30), lines per order (q15) |
| `single_table` | 3 | controls: nothing to go wrong |
| `keyless_table` | 2 | audit_log joined to customers |

A question has one or more kinds, so the column adds up to more than 30.

## Arms

All three arms get the same instructions, the same tool and the same question text; only the description of the data
after the instructions differs, and each arm's text starts with the one before it (the tests check this).

| Arm | What the agent is told | Size (about) |
| --- | --- | --- |
| A | schema only: every table with its columns and types, and that the database is SQLite | 200 tokens |
| B | A + Krusgraph's checked plan: each table's grain (its key and rule, counted unique), each relationship with its rule and its count (every value finds its row), the join paths of two or more hops, the amounts that a join repeats with what to do instead, the order amount that is not stored, and same-named columns the plan does not link | 2 100 tokens |
| C | B + the semantic model draft of the shop: `relationships.tmdl` (with `ship_to_id` inactive and why), and every suggested measure with the note Krusgraph writes above it | 2 900 tokens |

Arm B and C are rendered by the engine (`infer.plan` with the rows, `evidence.validate`, `paths.join_path`,
`amounts.order_amount_measures`, `semantic_model.draft`); nothing in them is written for these questions. Row counts are
left out (`unique in all 10 rows` would answer "how many customers?"), and the tests check that no gold answer, gold SQL
or trap SQL appears in any arm's text. C is worth having for a reason of its own: the model draft makes `ship_to_id`
inactive, which is right for a Power BI filter path and could pull an agent toward the customer's addresses; whether more
context helps or hurts is part of what is measured.

## The skill arms (round SK3)

What does the skill `krusgraph-data-architecture` (`plugin/krusgraph-data-architecture/`, `docs/DATA-ARCHITECTURE-SKILL.md`)
add, alone and together with the map? Two more arms, on the same questions, instructions and tool:

| Arm | What the agent is told | Size (about) |
| --- | --- | --- |
| A | schema only: **no skill** | 200 tokens |
| S | A + **the skill's text**: `SKILL.md` without its frontmatter and the general reference files it routes to (`skill_files()` reads the list from `SKILL.md`), byte for byte as they are in the repository | 13 600 tokens |
| T | S + **Krusgraph's map**, the same text arm B adds | 15 500 tokens |

The skill's system files (SAP, Dynamics 365, Salesforce, Younium) are not loaded: the shop is none of those systems,
and they would add about 65 000 tokens no question needs. Arm S gives the agent every general file at once; an agent
that uses the skill for real opens only the file that matches the question, so S is the skill at its largest. The
tests check that the skill's text names no table and no distinctive column of the benchmark's schemas and holds no
gold answer or gold SQL (`tests/test_sk3_skill_benchmark.py`).

```bash
python examples/agent_benchmark/agent_benchmark.py --coverage                               # offline, by rules
python examples/agent_benchmark/agent_benchmark.py --model replay-gold --arms A,S,T         # offline, the plumbing
python examples/agent_benchmark/agent_benchmark.py --estimate --arms A,S,T                  # offline, the cost
# the measurement itself: a local script, not run in CI, needs a key and spends money
ANTHROPIC_API_KEY=... python examples/agent_benchmark/agent_benchmark.py \
    --model claude-opus-5-5 --arms A,S,T --repeats 3 --out runs/sk3
```

### What was produced offline on 30 November 2026

No model has answered these questions. What can be said without one is what each arm's text holds, and
`--coverage` reads that off by two rules (`coverage()` in the harness):

- **Gold join conditions stated**: the join conditions of the questions' gold SQL (43, in the 21 questions that
  join), aliases resolved, looked up in the arm's text as `schema.table.column = schema.table.column`. A fact about
  this database: either the text states the join or the agent has to find it.
- **General rules stated**: eleven rules, one or more per kind of trap in `questions.json` (`RULES` in the harness:
  a join that matches more than one row repeats the amount; count the thing by its key, not the joined rows; an
  average is taken at the grain of the thing averaged; and so on), each with a pattern for its wording. A kind of
  trap is covered when every rule of that kind is stated. This is a checklist written by round SK3 for the skill's
  own text. It says a rule is written down, not that a model follows it.

Output of `python examples/agent_benchmark/agent_benchmark.py --coverage --arms A,B,S,T` on this commit:

| Arm | Context (about, tokens) | Gold join conditions stated | Questions with every join stated | General rules stated | Kinds of trap with every rule stated |
| --- | --- | --- | --- | --- | --- |
| A (schema only) | 200 | 0 of 43 | 0 of 21 | 0 of 11 | 0 of 8 |
| B (schema + Krusgraph's checked plan) | 2059 | 43 of 43 | 21 of 21 | 0 of 11 | 0 of 8 |
| S (schema + the data architecture skill's text) | 13617 | 0 of 43 | 0 of 21 | 11 of 11 | 8 of 8 |
| T (S + Krusgraph's checked plan) | 15476 | 43 of 43 | 21 of 21 | 11 of 11 | 8 of 8 |

The same command with `--skill-dir` pointed at the skill as round SK2 shipped it (commit `3ada8fea`, version 1):
arm S 6 989 tokens, 0 of 43 joins, **4 of 11 rules, 1 of 8 kinds**. The seven rules version 1 stated nowhere
(`derived_amount`, `count_distinct`, `average_grain`, `keyless_table`, `same_name`, `two_paths`, `chain_of_hops`) are
what round SK3 wrote into `grain-and-keys.md`, `doubled-totals.md` and `counting.md`.

How to read it, and what it is not:

- It is **not an accuracy**, and nothing here says an agent answers more questions correctly with the skill. That
  needs the run above.
- The two additions are different in kind. The skill states rules and no fact about the database (0 of 43 joins, as
  it should: it reads no data). The map states every join the gold SQL uses and none of the general rules in the
  skill's words. Whether an agent needs the rules once it has the map, and how much the rules help without the map,
  is the question arms S and T are there to answer.
- **11 of 11 is by construction.** Round SK3 wrote the checklist and then wrote the missing rules into the skill.
  The figure that carries information is version 1's 4 of 11: which kinds of trap the skill said nothing about.
- **Round SK3 read `questions.json` before editing the skill.** The rules it added are general (the skill names no
  table or distinctive column of the shop, and the tests check it), but they were chosen with these traps in view. A
  result of arm S on these 30 questions is therefore not a held-out test of the skill. The held-out questions of the
  external reviewer below are, and a claim about the skill needs them.
- The skill costs context: arm S is about 68 times arm A and 6.6 times arm B. `--estimate --arms A,S,T` gives, on
  the same assumptions as below (not measurements), about $25 for Opus 5.5, $12 for Sonnet 5.5 and $0.70 for Haiku
  5.5 at three repeats with prompt caching (up to $66, $33 and $1.70 without).

## The agent

One tool, `execute_sql` (one read-only SQLite query, at most 50 rows back, or the error), a manual loop on the Messages
API (`AnthropicClient`), at most 12 turns per question. The final message ends with `ANSWER: <JSON>`. The model client is
pluggable: `ReplayClient` plays a script (the tests, and `--model replay-gold`, which answers every question with its own
gold SQL to test the plumbing). Every question starts a new conversation; the system prompt is marked for prompt caching,
so the arm's text is paid in full once per arm and repeat and read from the cache afterwards.

## Metrics

Per model and arm, over every question and repeat:

- **accuracy**: the share answered correctly, as the mean over repeats with the standard deviation between repeats and
  each repeat's own figure; also per kind of question. Correct means exact match against the gold answer with a numeric
  tolerance (relative 1e-4, absolute 0.01, in `questions.json`), text without case or surrounding space, rows as a
  multiset unless the question asks for an order. An answer that cannot be parsed is wrong and counted (`unparsed`).
- **tool calls** per question, and **SQL errors** per question (a query that failed and had to be retried);
- **turns** per question (requests to the API);
- **input and output tokens** as `usage` reports them, with cache reads and cache writes apart;
- **wall time** per question.

## Fairness

- The same model, effort (`--effort`, default `medium`), instructions, tool, question text and question order in every
  arm. The arms alternate within each repeat, so drift in the API during a run falls on all of them.
- **Temperature cannot be held fixed.** The current models do not accept `temperature`, and their thinking cannot be
  turned off (Opus 5.5) or is adaptive; the run varies by itself. That is why it repeats: **at least 3 repeats** (5 for a
  number to be quoted), and the report gives the spread between repeats, not one figure.
- **No server-side fallback.** A request a model declines is recorded as a wrong answer (`stop_reason` is kept), not
  answered by another model, which would mix models within one arm.
- The run records a hash of `questions.json` and of each arm's text, so two runs are comparable only when they match.

## Models

Proposed, with the IDs and prices of the claude-api reference as cached on 3 November 2026 (check the pricing page before
quoting a cost):

| Model | ID | $ per million input / output tokens | Why |
| --- | --- | --- | --- |
| Claude Opus 5.5 | `claude-opus-5-5` | 4 / 20 | the default model; the main comparison |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` | 2 / 10 | the cheaper everyday model, at half Opus's price |
| Claude Haiku 5.5 | `claude-haiku-5-5` | 0.10 / 0.50 | a small model, where a map may matter most |

Fable 5.2 (`claude-fable-5-2`, 8 / 40) is left out of the first run: it costs twice Opus and a ceiling is not the
question.

## Estimated cost of a full run

30 questions × 3 arms × 3 repeats = 270 conversations per model, about 1 080 requests at the assumed four turns each.
From `--estimate`, assuming four turns per question, 350 tokens per tool result and 700 output tokens per turn (thinking
at medium effort included), contexts at four characters per token:

| Model | With prompt caching | Without caching (upper bound) |
| --- | --- | --- |
| `claude-opus-5-5` | about $23 | about $31 |
| `claude-sonnet-5-5` | about $11 | about $16 |
| `claude-haiku-5-5` | about $0.60 | about $0.80 |

All three models, 3 repeats: about $35 (up to $48). Five repeats multiply by 5/3 (Opus about $38). These are assumptions,
not measurements: thinking tokens can make the output several times larger. Run one repeat of one model first, read the
mean tokens from its report, put them in `EST` and estimate again. Arm A's context may be below the smallest cacheable
prefix and then is not cached, which the estimate ignores (it is the cheapest arm either way).

## Threats to validity, and what answers them

| Threat | Mitigation |
| --- | --- |
| **Synthetic data.** Invented rows, clean values, no history. | Say so in every claim. A second set (the SAP-shaped samples, or a customer's schema with permission) is a later phase. |
| **A small schema.** Seven tables plus two; an agent can read the whole schema in one query. | It makes the test *harder* for the map: the gap on a 7-table schema is a lower bound for a larger one only as a hypothesis, never as a claim. |
| **We built both the map and the questions.** The questions were written by the same round that wrote the harness, knowing the shop's traps and Krusgraph's rules, and the round had seen the plan's output (it is public: `fabric-backend demo`, `docs/LIVE-TEST.md`). | The questions file is frozen before the first paid run (its hash is in every result). An **external reviewer** (`docs/MISSING-EVIDENCE.md`) reads the questions and gold SQL, and writes **held-out questions of their own without seeing arm B's text**; those are scored and reported as a separate row. A result is quoted only when it holds on the held-out set too. |
| **Questions built around traps.** 13 of 30 carry a trap query, more than everyday questions would. | Report accuracy per kind, the three control questions apart, and never as one headline over all 30 alone. |
| **The answer format.** A right number in the wrong shape scores wrong. | The same format in every arm; `unparsed` is reported; a reviewer reads every disagreement between arms in `results.json`. |
| **One run, one day.** | At least three repeats, the spread reported, the date, model IDs and hashes recorded. |

## What may be claimed afterwards

Nothing before the run. After a run that is complete (every arm, every repeat, the held-out set scored), only what the
report shows, with its numbers, its date and the condition sentence, for example:

- "On Krusgraph's synthetic shop, Claude Opus 5.5 with Krusgraph's checked plan answered X of 30 business questions
  correctly against Y of 30 with the schema alone (mean of N runs, spread ±Z), using P% fewer tool calls."
- Per kind, when the kind holds on the held-out set: "the gap is on questions where a join repeats rows".
- That more context hurt or did not help, if it did (arm C, or B on the control questions).

Not claimable from it: anything about customers' data, about Fabric's data agent (this agent is a SQL agent on SQLite,
not Fabric), about other models than those run, about larger schemas, or "X times more accurate" without the counts.

**The condition sentence** that goes with every figure: *"Measured by Krusgraph on its own synthetic shop (seven
tables), with questions and gold answers written by Krusgraph [and reviewed by NAME]; model MODEL, N repeats, DATE.
A small synthetic test, not a measurement on customer data."*
