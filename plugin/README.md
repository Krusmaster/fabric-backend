# Claude plugin packages

`krusgraph/` is the Claude plugin for Krusgraph: the hosted connector (`https://krusgraph.com/mcp`) bundled with the
thirteen skills for people who build Power BI reports, the skill `fabric-graph-backend` and the commands
`/krusgraph:plan`, `/krusgraph:document` and `/krusgraph:explain-schema`. It plans keys and relationships for a Microsoft Fabric source, checks them against the
data, creates the GraphQL API when you say so, and writes the hand-over documents from the same plan.

It requires a Microsoft Fabric workspace and a Microsoft Entra work account; the connector signs you in with
Microsoft and runs with your permissions.

Install for one Claude Code session: `claude --plugin-dir plugin/krusgraph` (the connector needs its own address to sign
in there: `krusgraph/README.md`, *Install*). Validate before a release:
`claude plugin validate --strict plugin/krusgraph`. `tests/test_plugin.py` checks the manifest, the server reference
and the skill and command frontmatter in CI; `tests/test_skills1_jobs.py` runs each job skill's tool calls on the invented
demos. The package is not published yet; `docs/PUBLISHING.md` describes how
it is submitted as a plugin bundle next to the connector when the maintainer decides to.

Details, requirements and data handling: `krusgraph/README.md`.

`krusgraph-data-architecture/` is a second plugin with one skill and no connector: `krusgraph-data-architecture`,
reference knowledge about how SAP, Dynamics 365, Salesforce and Younium tables relate, generated from the knowledge
packs by `python -m fabric_backend.skill_reference --write` (a test fails when it differs from the packs). The `krusgraph`
plugin carries the same skill as a generated copy. `docs/DATA-ARCHITECTURE-SKILL.md` covers installing it in Claude
Code, claude.ai and the Claude API.

`../.claude-plugin/marketplace.json` lists both plugins, so `/plugin marketplace add Krusmaster/fabric-backend` finds
them. Validate it with `claude plugin validate --strict .` from the repository root. Adding the marketplace is the
user's step; nothing is submitted to Anthropic's directory.
