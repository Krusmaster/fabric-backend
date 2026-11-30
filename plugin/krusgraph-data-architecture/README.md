# Krusgraph data architecture (skill only)

A plugin with one skill, `krusgraph-data-architecture`, and nothing else: no connector, no MCP server, no commands, no
scripts. It gives Claude reference knowledge about how the tables of source systems relate before they are joined:

- **General files**: grain and keys, totals, counts and averages that go wrong in a join, star schema, medallion
  layers, semantic models (with Direct Lake), model hygiene (unused measures and columns, model size), links between
  systems, and the counts as SQL.
- **System files**, generated from Krusgraph's public knowledge packs (`fabric_backend/packs/`): SAP (order to cash,
  procure to pay, finance, business partner, CDS views), Dynamics 365 (Dataverse, Business Central), Salesforce and
  Younium. Per table its level, key and amounts; per link its columns, cardinality and condition; the known traps; and
  the source of each claim, with whether it was opened.

**Status.** Every pack is `proposed`: written from public documentation, not yet reviewed by its maintainer, and no
link has been counted against a real customer system. Every system file says so on its first lines. A link from the
skill is a candidate to count on your rows.

The same skill is also part of the `krusgraph` plugin, next to the connector. Install this plugin when you want the
knowledge without connecting anything.

## Install

- **Claude Code, from this repository's marketplace:** `/plugin marketplace add Krusmaster/fabric-backend`, then
  `/plugin install krusgraph-data-architecture@krusgraph`. In one step on Claude Code 2.1.275 or later:
  `/plugin install krusgraph-data-architecture --marketplace Krusmaster/fabric-backend`.
- **Claude Code, from a checkout:** `claude --plugin-dir plugin/krusgraph-data-architecture`.
- **claude.ai and the Claude API:** upload the skill folder `skills/krusgraph-data-architecture` as a zip; see
  `docs/DATA-ARCHITECTURE-SKILL.md` in the repository.

Nothing is published to Anthropic's directory. The marketplace file in this repository lists the plugin; adding it is
the user's own step.

## Data

The skill reads no data and sends nothing anywhere. It is Markdown only. Source and licence (MIT):
https://github.com/Krusmaster/fabric-backend.
