# The data architecture skill (`krusgraph-data-architecture`)

Round SK2, 29 November 2026. Version 1: the public skill, generated from the current packs. Nothing is published.

## What it is

An Agent Skill: a folder with `SKILL.md` and Markdown reference files that Claude (and other agents that read the
format) loads when a question is about joining or modelling source-system tables. It is knowledge, not a tool: it reads
no data, connects to nothing and has no scripts.

- **Hand-written files**: `SKILL.md` (the rules and the working order: grain, key, link, amounts, then sum) and
  `reference/grain-and-keys.md`, `doubled-totals.md`, `star-schema.md`, `medallion.md`, `semantic-models.md`,
  `cross-system.md` (its introduction) and `counting.md` (four counts as SQL). `NOTICE.md` holds the licence and the
  independence line.
- **Generated files**: one reference file per system area, written from `fabric_backend/packs/` by
  `python -m fabric_backend.skill_reference --write`: `sap-order-to-cash.md`, `sap-procure-to-pay.md`,
  `sap-finance.md`, `sap-business-partner.md`, `sap-cds-views.md`, `dynamics365-dataverse.md`,
  `dynamics365-business-central.md`, `salesforce.md`, `younium.md`; the list of links between two systems in
  `cross-system.md`; the system table in `SKILL.md`; the pack versions in `NOTICE.md`.

Each generated file opens with the pack's status, from its manifest: today **"Status: proposed."** for all four packs,
the number of cited sources that were opened when the pack was written, and the number of links counted on a real
system (0). A source that was not opened says "Not opened; cited from public knowledge and unverified". A link the pack
lists but does not apply says "listed, not applied" with its condition.

## Where it lives

| Path | What |
| --- | --- |
| `plugin/krusgraph-data-architecture/skills/krusgraph-data-architecture/` | The skill. Hand-written files are edited here |
| `plugin/krusgraph-data-architecture/` | A plugin with this skill only: no MCP server, no commands |
| `plugin/krusgraph/skills/krusgraph-data-architecture/` | A generated copy in the `krusgraph` plugin, next to the connector (a plugin cannot point outside its own folder) |
| `.claude-plugin/marketplace.json` | A Claude Code marketplace listing both plugins |
| `fabric_backend/skill_reference.py` | The generator. It reads `sap_pack.load` and `pack_manifest.load` only |
| `tests/test_sk2_data_architecture_skill.py` | Fails when a regeneration would change a file, and checks the format rules below |

The three skills have separate jobs, and their descriptions say so: `fabric-graph-backend` runs the connector's tools,
`krusgraph` (the command line, `fabric_backend/skills/SKILL.md`) runs the CLI, and `krusgraph-data-architecture` is
knowledge that works without either.

**After a pack changes**, run `python -m fabric_backend.skill_reference --write` and commit the changed files; without
arguments the command lists what is stale and exits 1. A new pack, or a new module in a pack, gets a file of its own
without a change to the generator (`FILES` in the module only groups and names the current ones).

## Install

Custom skills do not sync between Claude's surfaces: each one is a separate install.

### Claude Code

- **From this repository's marketplace**: `/plugin marketplace add Krusmaster/fabric-backend`, then
  `/plugin install krusgraph-data-architecture@krusgraph` (the skill alone) or `/plugin install krusgraph@krusgraph`
  (the connector with both skills). From the shell: `claude plugin marketplace add Krusmaster/fabric-backend` and
  `claude plugin install krusgraph-data-architecture@krusgraph`. The repository is large; `--sparse .claude-plugin
  plugin` limits the checkout to the folders the plugins need.
- **As a personal or project skill**: copy the folder `plugin/krusgraph-data-architecture/skills/krusgraph-data-architecture`
  to `~/.claude/skills/` (all projects) or to a project's `.claude/skills/`.
- **For one session from a checkout**: `claude --plugin-dir plugin/krusgraph-data-architecture`.

A plugin installed from a marketplace updates only when its `version` in `plugin.json` changes, so a change to the skill
reaches marketplace users only with a new version in both `plugin.json` files.

Checked on 29 November 2026 in this repository with Claude Code 2.1.332: `claude plugin validate --strict` passes for
both plugins and for the marketplace, and adding the marketplace from a local checkout and installing both plugins
worked (`claude plugin details` lists the skill in each). Not tried from GitHub: the marketplace file is not on `main`
until this change is merged.

### claude.ai (and the desktop app)

1. Make a zip whose top folder is named like the skill:
   `cd plugin/krusgraph-data-architecture/skills && zip -r krusgraph-data-architecture.zip krusgraph-data-architecture`.
2. Turn on code execution: Settings, Capabilities. In a Team or Enterprise organisation an owner turns it on under
   Organization settings, Plugins & skills, Policy.
3. Customize, Skills, "+", "+ Create skill", "Upload a skill", and choose the zip.
4. In Team and Enterprise, the skill can be shared with people from its menu ("Share"), or published to the whole
   organisation ("Publish to org") when an owner has allowed it.

**Which plans.** The two Anthropic pages disagree, and this is the discrepancy the design (SK1) noted: the Help Center
article "Using Skills in Claude" lists Free, Pro, Max, Ultra, Team and Enterprise; the Agent Skills overview says custom
skills are available on Pro, Max, Ultra, Team and Enterprise. Both say code execution must be on. Until they agree,
say "Pro, Max, Ultra, Team and Enterprise; the Help Center also lists Free".

A zip in claude.ai never updates itself. `NOTICE.md` names the pack versions the copy holds.

### Claude API

Skills run in the code execution container, which has no network access; this skill needs none.

1. Upload the files (each with its path inside the folder) to `POST /v1/skills`. The upload must hold `SKILL.md` at the
   top of one folder and stay under 30 MB uncompressed; this skill is about 0.3 MB.

   ```bash
   cd plugin/krusgraph-data-architecture/skills
   args=(); for f in $(find krusgraph-data-architecture -type f); do args+=(-F "files[]=@$f;filename=$f"); done
   curl -X POST "https://api.anthropic.com/v1/skills" \
     -H "x-api-key: $ANTHROPIC_API_KEY" -H "anthropic-version: 2026-10-21" "${args[@]}"
   ```

2. Name it in a Messages request, with the code execution tool:

   ```json
   "container": {"skills": [{"type": "custom", "skill_id": "<the id the upload returned>", "version": "latest"}]},
   "tools": [{"type": "code_execution_20250825", "name": "code_execution"}]
   ```

   Up to 20 skills per request. An uploaded skill is visible to the whole workspace.

### Other agents

The format is open: copy the skill folder to wherever the agent reads skills. The licence is MIT.

## Format rules the test checks

From Anthropic's documentation, read 29 November 2026: `name` at most 64 characters, lowercase letters, digits and
hyphens, no XML tags, not containing "anthropic" or "claude"; `description` non-empty, at most 1,024 characters, no
XML tags, saying what the skill does and when to use it, in the third person (and, for Claude Code's listing, at most
1,536 characters together with `when_to_use`); the `SKILL.md` body under 500 lines; reference files linked directly from
`SKILL.md`, one level deep; a table of contents in each reference file over 100 lines. The repository's own rules on
top: no reference file over 400 lines, every table, relationship and trap of the packs in exactly one file, the status
line in every generated file, no unopened source presented as read, only Markdown in the skill, and every MCP tool the
skill names defined on the server.

## Evaluation scenarios (written, not run)

The design asks for evaluations before the text, each run without and with the skill. They are written here and have
not been run in this round:

1. "Sum the order value per customer from VBAK and VBAP." Expected: the net value is on both levels; the header value is
   not summed over the items; the client (MANDT) is part of the join.
2. "How do Opportunity, Account and Contact relate?" Expected: the links with their source, called candidates.
3. A schema from no known system. Expected: asks for the grain, proposes to count, invents no links.

## Not done in version 1

- No release zip in a workflow (`.github/workflows/` is protected), and nothing is published: no marketplace
  submission, no listing in Anthropic's directory, no upload to claude.ai or the API. Each needs the maintainer's own yes.
- No engine change: the engine does not read `review_status`, the skill only reports it.
- The local skill per organisation (`org-links.md`, `skill_draft`) is version 2 and is not built.

## Sources

- Agent Skills overview: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- Using Agent Skills with the API: https://platform.claude.com/docs/en/build-with-claude/skills-guide
- Using Skills in Claude (Help Center): https://support.claude.com/en/articles/12512180-using-skills-in-claude
- Claude Code skills: https://code.claude.com/docs/en/skills
- Claude Code marketplaces: https://code.claude.com/docs/en/plugin-marketplaces and the marketplace reference,
  https://code.claude.com/docs/en/plugins/marketplace-reference.md
- Claude Code plugin manifest: https://code.claude.com/docs/en/plugins-reference

All read on 29 November 2026.
