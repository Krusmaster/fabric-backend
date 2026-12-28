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
4. **The tag and the GitHub Release for 0.8.1**: follow [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md). The changelog section and
   the version numbers are ready. Only the founder publishes releases (`CONTRIBUTING.md`: agents do not publish anywhere).

## After this round's push

*28 December 2026: the first item is done; a merge to `main` deploys on its own now (`docs/AUTO-DEPLOY.md`).*

- Redeploy so that krusgraph.com serves `/trust`, the new footer link, the paragraph on `/pricing`, the comparison on
  `/choose` and the "(experimental)" titles in the tool list: `bash deploy/krusgraph.sh --update`.
- The repository stays public under the MIT licence (the founder's decision of 10 November 2026).
