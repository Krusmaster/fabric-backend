# Notice

**Licence.** MIT, as the rest of `Krusmaster/fabric-backend` (https://github.com/Krusmaster/fabric-backend), where
this skill is kept. Copyright (c) Gustav Kruse.

**Independence.** Krusgraph is independent. It is not affiliated with, certified or endorsed by SAP, Microsoft,
Salesforce or Younium. Their product and table names are used only to describe the tables they document.

**Where the system files come from.** Each file under `reference/` whose name starts with a system (`sap-`,
`dynamics365-`, `salesforce`, `younium`) and the generated part of `cross-system.md` are written by
`python -m fabric_backend.skill_reference --write` from the knowledge packs in `fabric_backend/packs/`. A test in the
repository fails when they differ from the packs. Every claim names its source, and every source says whether it was
opened when the pack was written.

**Status.** Every pack below is `proposed`: written from public documentation and not yet reviewed by its maintainer.
No link has been counted against a real customer system. This copy does not update itself; the Krusgraph connector,
when connected, reads the packs as they are in the running service, which may be newer.

**A wrong link?** Report it with the issue form "A wrong relationship" at
https://github.com/Krusmaster/fabric-backend/issues (the table, the columns, what was shown and what is right; no
customer data).

## Pack versions in this copy

<!-- generated: packs begin -->
| Pack | Version | Status | Tables | Relationships | Traps | Sources opened |
| --- | --- | --- | --- | --- | --- | --- |
| `dynamics365` | 0.1.0 | proposed | 37 | 101 | 14 | 50 of 50 |
| `salesforce` | 0.1.0 | proposed | 21 | 96 | 13 | 50 of 51 |
| `sap` | 0.2.0 | proposed | 79 | 189 | 45 | 38 of 55 |
| `younium_salesforce` | 0.2.0 | proposed | 11 | 18 | 10 | 0 of 5 |
<!-- generated: packs end -->
