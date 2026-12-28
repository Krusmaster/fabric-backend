# What only the founder can do

Settings and steps outside the repository that no session can change: GitHub settings, releases and anything that
needs the founder's own sign-in. Round n205, 10 November 2026. Tick an item off by deleting it in a commit.

## GitHub repository settings (Krusmaster/fabric-backend)

So that someone who finds the repository sees at once what it is (the reviewer of 10 November 2026 found the idea
strong and the biggest obstacle to be trust, not technology).

1. **Description** (the gear next to *About* on the repository's front page):
   `Krusgraph: keys and relationships for Microsoft Fabric tables, checked against the rows`
2. **Website** (same dialog): `https://krusgraph.com`
3. **Topics** (same dialog): `microsoft-fabric`, `mcp`, `graphql`, `data-modeling`, `power-bi`, `krusgraph`
4. **A GitHub Release for the current version**: *Releases* → *Draft a new release* → tag `v0.8.1` on `main` (the
   version in `pyproject.toml`, `fabric_backend/__init__.py` and `server.json`; SE1 raised it from 0.8.0 for the MCP
   Registry, `docs/INDEXING.md`), title `v0.8.1`, notes from `CHANGELOG.md` since 0.8.0. Only the founder publishes releases (`CONTRIBUTING.md`: agents do not publish anywhere).

## After this round's push

*28 December 2026: the first item is done; a merge to `main` deploys on its own now (`docs/AUTO-DEPLOY.md`).*

- Redeploy so that krusgraph.com serves `/trust`, the new footer link, the paragraph on `/pricing`, the comparison on
  `/choose` and the "(experimental)" titles in the tool list: `bash deploy/krusgraph.sh --update`.
- The repository stays public under the MIT licence (the founder's decision of 10 November 2026).
