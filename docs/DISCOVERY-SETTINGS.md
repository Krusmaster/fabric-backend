# Discovery settings outside the repository (a draft for the maintainer)

Round AGT2, 4 December 2026. Nothing here has been applied: the GitHub settings below change only when the maintainer
changes them. The rest of the round (the README's first screen, `AGENTS.md`, the tool-selection eval set) is in the
repository and tested by `tests/test_agt2_machine_discovery.py`.

## 1. What the site already serves for machines

Checked on this branch with the test client (`tests/test_agt2_machine_discovery.py`, with the detailed tests in
`tests/test_se1_crawlers.py`, `tests/test_site.py` and `tests/test_ai1_ai_readable.py`). All of it is built by
`fabric_backend/discovery.py`, `fabric_backend/pages.py` and `fabric_backend/server.py`.

| Address | What it is | Spec or convention |
| --- | --- | --- |
| `/llms.txt` | summary with links to the Markdown version of each page | llmstxt.org |
| `/llms-full.txt` | every docs page (Answers included), the security policy and the blog in one plain-text file, from the same source as the pages | the llms.txt convention's companion file |
| `/<page>.md` | the Markdown twin of each docs page, linked from the page with `rel="alternate"` | de-facto |
| `/sitemap.xml` | the public pages with a `lastmod` each | sitemaps.org |
| `/robots.txt` | every crawler, AI crawlers included, may read the site; only private paths are kept out | RFC 9309 |
| `/mcp/server-card` | MCP Server Card: name, version, title, description, icons, the streamable-HTTP remote | SEP-2127 (as recorded in `discovery.py`) |
| `/.well-known/ai-catalog.json` | AI Catalog entry pointing at the Server Card | as recorded in `discovery.py` |
| `/.well-known/oauth-protected-resource` (and `/mcp`, `/mcp/connect` variants) | OAuth protected resource metadata, when sign-in is configured | RFC 9728 |
| `/.well-known/oauth-authorization-server/oauth` | authorization server metadata of client registration | RFC 8414 |
| `/.well-known/security.txt` | security contact | RFC 9116 |
| `/.well-known/glama.json` | Glama's ownership file, only on krusgraph.com | Glama |
| `/` | schema.org `SoftwareApplication`, `Organization` and `WebSite` JSON-LD | schema.org |
| `server.json` (in the repository) | the MCP Registry entry, remote `https://krusgraph.com/mcp/connect` | MCP Registry schema 2025-12-11 |

**robots.txt policy.** The founder's decision of 29 November 2026 (round SE1, recorded in `discovery.py` and
CHANGELOG.md): every crawler may read the site, AI search, assistant and training crawlers included (OAI-SearchBot,
ChatGPT-User, GPTBot, Claude-SearchBot, Claude-User, ClaudeBot, PerplexityBot, Perplexity-User, Google-Extended,
Applebot-Extended, CCBot, Meta-ExternalAgent); only private paths (`/mcp`, `/oauth/`, `/admin/` and others) are kept
out, for everyone. Round AGT2 changed nothing there.

### Not added, and why

- **`/.well-known/mcp/server-card.json`** (or another well-known path for the Server Card). Some drafts of the MCP
  discovery proposals named a well-known path; the text of the spec is not in this repository or in the installed
  `mcp` package (2.3.0), so the path could not be verified. The site keeps the card where `discovery.py` already
  serves it, at the streamable-HTTP URL + `/server-card`, listed in the AI Catalog. Proposal: once the MCP
  specification names a well-known path in its published text, serve the same `server_card()` there as well (one
  route in `server.py`, one line in `ALLOWED_UNDER_PRIVATE` if it sits under `/mcp`, one test).
- **`/server.json`** on the site. The MCP Registry reads `server.json` from the publisher, not from the website; no
  convention for serving it was found.

## 2. GitHub: repository description

Today (read with the GitHub API on 4 December 2026): "Tables in Fabric → a GraphQL backend for Lovable, Cursor and
Claude Code. One call." It names only the GraphQL API and says "One call", which the guided path (plan, check, decide,
dry run, create) no longer is.

Proposed (196 characters; GitHub's length limit was not checked in this round, and the text is well under the 350 often quoted):

```text
MCP server for Microsoft Fabric: finds the keys and relationships of your tables by fixed rules, checks them against the rows, and builds a GraphQL API, a semantic model, a report and an ontology.
```

Website field: keep `https://krusgraph.com`.

## 3. GitHub: topics

GitHub allows 20 topics; the repository has 20 today. Proposed set of 20, with what changes:

| Topic | Change | Why |
| --- | --- | --- |
| `mcp` | keep | |
| `mcp-server` | add | the term people and registries search for |
| `model-context-protocol` | add | the protocol's full name |
| `microsoft-fabric` | keep | |
| `microsoft-fabric-lakehouse` | keep | |
| `microsoft-fabric-pipelines` | keep | `create_pipeline` |
| `power-bi` | keep | |
| `semantic-model` | add | `create_semantic_model` |
| `graphql` | keep | `create_backend`, `query_graphql` |
| `ontology` | keep | `create_ontology` (Fabric IQ) |
| `sap` | keep | the SAP pack |
| `data-engineering` | keep | |
| `data-modeling` | add | keys and relationships |
| `data-quality` | add | the check: unique keys, orphans, doubled totals |
| `lakehouse` | add | |
| `data-warehouse` | add | warehouses are a source |
| `dbt` | add | `dbt_schema` |
| `ai-agents` | add | the server is used by AI assistants |
| `rayfin` | keep | `rayfin_connector` |
| `krusgraph` | keep | |

Removed: `graph-database`, `graph-algorithms`, `graphs`, `graph` (Krusgraph is not a graph database; the word brings
the wrong searches), `data-analysis`, `data-analytics`, `database` (too wide), `microsoft-fabric-data-engineer` (a
role's name), `sap-hana` (Krusgraph reads SAP tables landed in Fabric, not a HANA database).

## 4. GitHub: social preview

The image GitHub shows when the repository link is shared. GitHub's documentation (not re-read in this round) asks for PNG, JPG or GIF under 1 MB, at least
640 × 320, best at 1280 × 640. The site's own card, `fabric_backend/static/og.png` (1200 × 630, 30 KB), fits the
limits; GitHub may crop its edges slightly. Text for the image, if a new one is made:

```text
Krusgraph
See how your Fabric tables connect: the rule behind every link, and the row counts from the check.
MCP server for Microsoft Fabric · krusgraph.com/mcp/connect · open source (MIT)
```

## 5. Steps for the maintainer

1. Nothing to merge first: round DISC's pull request (#304) and this page are on `main`.
2. On https://github.com/Krusmaster/fabric-backend, the gear icon next to **About**:
   1. **Description**: paste the text of section 2.
   2. **Website**: leave `https://krusgraph.com`.
   3. **Topics**: remove the nine topics listed as removed in section 3, add the nine listed as added, and check that 20
      remain.
   4. **Save changes**.
3. **Settings**, **General**, **Social preview**, **Edit**, **Upload an image**: upload `fabric_backend/static/og.png`
   (or a 1280 × 640 image with the text of section 4). Check the preview.
4. Optional, after the next deploy: open `https://krusgraph.com/llms-full.txt` and `https://krusgraph.com/mcp/server-card`
   and check that they show the new build's version.

## 6. Findings from the tool-selection eval set

`tests/data/tool_selection_eval.jsonl` holds 57 prompts (39 English, 18 Swedish; business and technical wording) and
the tool a good agent should pick first. A lexical check (no AI model) asks whether each prompt shares a key term with
its tool's name, title and description. Eight prompts share none; they are recorded in the test, not fixed by adding
keywords:

- **Swedish wording (6 prompts).** The tool descriptions are English only, so "omsättningen dubbelt så stor",
  "påverkas om vi tar bort kolumnen", "rapporten blev rätt", "dokumentation till överlämningen", "några rader" and
  "arbetsytor" match nothing. An assistant translates these well; a lexical or embedding search over the listing may
  not. Possible fix, for a later round: one short Swedish phrase in the descriptions of the most-asked tools, only
  where it is accurate.
- **Impact wording (`lineage`).** "What breaks if I rename a column" shares no term with lineage's description,
  which says "what a change to it reaches". Possible fix: name "impact of a change, such as renaming or dropping a
  column", if that matches what the tool reports.
- **"What can you do?" (`start`).** All function words. The `start` description contains the phrase itself, which a
  term check cannot see; no change needed.

Weaker matches, where the expected tool shares terms but other tools share more: "We need an API so our web app can
read customers and orders" ranks `create_backend` tenth (many descriptions mention an API), and "How are the tables in
our lakehouse connected" ranks `plan_backend` third (its description says relationships, not "connect").

## 7. The tool-choice eval (BM25, offline)

`tests/data/tool_choice_eval.json` holds 40 questions (20 English, 20 Swedish) on the synthetic shop sample: the guided
start, the plan, the check, the drafts, `join_path`, `sample_rows`, the GraphQL readers, the creating tools with their dry
run, `verify_build` and `lineage`. Each has the tool an agent should call first, sometimes acceptable alternatives, and a
short reason. Unlike the set of section 6 it ranks every registered tool, so it shows which descriptions compete for the
same question.

Run it:

```
python tools/eval_tool_choice.py               # both sets: hit or MISS, the expected tool's rank, the first three
python tools/eval_tool_choice.py --set eval1   # one set only: eval1, agt2 (or all, the default)
python tools/eval_tool_choice.py --json        # the same as JSON
python -m pytest -q -p no:cacheprovider tests/test_eval1_tool_choice.py tests/test_evalmerge1_tool_choice.py
```

Since round EVALMERGE1 the same scorer also reads the set of section 6, `tests/data/tool_selection_eval.jsonl` (57
prompts), as "agt2"; the set above is "eval1". Both files keep their place and format (the term check of section 6 still
reads the JSONL file), and the scorer maps the AGT2 fields `prompt` and `expected_tool` to `question` and `expected`.
A question that is an exact duplicate of an earlier one (same words, same expected tool) is counted once; there are
none today, and no two questions differ only in case or punctuation either. The two sets do not share an id.

How it scores: each tool is one document, its name and its description as `tools/list` gives them with all tools
listed (`KRUSGRAPH_ADVANCED_TOOLS=1`); each question is ranked against them with Okapi BM25 (k1 1.2, b 0.75, no stemming).
A question is a hit at k when its expected tool or an acceptable one is among the first k (the AGT2 set has no acceptable
alternatives). The tests hold floors at what the descriptions reached on 26 December 2026, over 50 registered tools:

| Set | Questions | Top-1 | Top-3 | English top-1 / top-3 | Swedish top-1 / top-3 |
|---|---|---|---|---|---|
| eval1 | 40 (20 en, 20 sv) | 25 (62.5 %) | 29 (72.5 %) | 17 / 18 of 20 | 8 / 11 of 20 |
| agt2 | 57 (39 en, 18 sv) | 28 (49.1 %) | 41 (71.9 %) | 25 / 33 of 39 | 3 / 8 of 18 |
| combined | 97 (59 en, 38 sv) | 53 (54.6 %) | 70 (72.2 %) | 42 / 51 of 59 | 11 / 19 of 38 |

They also fail when an expected tool of either set is no longer registered, so a rename shows up by name.

How to read the misses: the script lists them worst first. "Shares no word with the question" means BM25 had nothing to
go on, so the rank is only the alphabetical order of the tools that score zero. On 26 December 2026 seven of the eleven
misses are Swedish questions of that kind (the descriptions are English only). The others are near misses where other
descriptions use the question's words more: "do they match what the dry run said" puts `create_report`,
`create_pipeline` and `create_semantic_model` above `verify_build`, and "is order_id unique, are there order lines whose
order is missing" puts `analysis_plan` and `sap_pack_draft` above `validate_plan`. A miss is a question about the
wording, to be weighed by a person; it is not fixed by adding keywords to a description, and a floor is raised only
when a description changed for its own sake.

Both sets together, 26 December 2026: 27 of 97 questions miss the top 3, 19 of them Swedish. Thirteen share no word
with their expected tool at all, all Swedish, and they are the worst: `verify_build` for "Stämmer det som byggdes med
torrkörningen?" and "Kolla att rapporten du byggde blev rätt" (rank 50 of 50, once in each set), `validate_plan` for
"Varför blir omsättningen dubbelt så stor ..." (49) and "Blir totalsumman dubbel ..." (50), `start` for "Jag är ny här"
(47), `sample_rows` for "Visa några rader ..." (46 and 43), `plan_backend` for "Vilka primärnycklar och främmande
nycklar ..." (33), `lineage` for "Vilka semantiska modeller och API:er bygger på ..." (31) and "Vad påverkas om vi tar
bort kolumnen ..." (27), `list_workspaces` for "Vilka arbetsytor ..." (30), `drift_monitor_draft` (23) and
`data_dictionary` for "dokumentation ... till överlämningen" (18). The worst English misses are near misses in AGT2's
set, where many descriptions share the question's words: `plan_backend` (rank 12) for "How are the tables in our
lakehouse connected", `create_data_agent` (12) for "a chat assistant in Fabric that answers questions" and
`create_backend` (10) for "an API so our web app can read customers and orders". Next steps, for a later round and a
person to weigh: a short accurate Swedish phrase in the descriptions of the tools that miss most (`verify_build`,
`validate_plan`, `sample_rows`, `lineage`, `start`, `list_workspaces`), then a measurement of whether a real model's
choices differ from BM25's with the manual mode below.
BM25's with the manual mode below.

What the scores do not say: anything about how a real model chooses. A model reads the whole listing and understands
Swedish, synonyms and context that BM25 does not. `python tools/eval_tool_choice.py --model <model id> [--out FILE]` asks a
Claude model through the Anthropic Messages API, one request per question, and records the first tool it calls (nothing
is executed). It is manual only: it costs money, needs the `anthropic` package, a key (`ant auth login`, or
`ANTHROPIC_API_KEY`) and network, and is not run in CI or by the tests. One run is one sample; it has not been run.
