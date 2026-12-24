# PERF1: less repeated work in the editor and its requests

23 December 2026, round PERF1. What the editor in Fabric loads when it opens, and what its requests to the engine
send to Fabric, counted on this repository's synthetic shop doubles with **invented latencies**. Nothing in this round
ran in Fabric: the numbers below say where a request waits and how often, measured locally; they are not a statement
about how long anything takes in a tenant. The code is `fabric_backend/perf1.py`; the harness that made the numbers is
`tools/perf1_harness.py`; the tests are `tests/test_perf1.py` and the workload's `perf1Parts.test.tsx`.

## 1. The editor's files

Built with `webpack --mode production` (the Dockerfile's build) on this branch and on `main` before it. Sizes in bytes;
gzip is `gzip -9` of the same file.

| What the editor loads when it opens | before (raw) | before (gzip) | after (raw) | after (gzip) |
| --- | ---: | ---: | ---: | ---: |
| runtime (chunk map) | in the main bundle | | 4,131 | 2,024 |
| main bundle (Fabric's client, i18next) | 190,144 | 54,308 | 186,667 | 52,643 |
| the editor (`kg-ui`) | 645,119 | 160,936 | 515,616 | 139,396 |
| React and Fluent UI | 732,334 | 210,007 | 732,334 | 210,011 |
| **total** | **1,567,597** | **425,251** | **1,438,748** | **404,074** |

What changed in the build (no switch; the pages are the same):

- **The next steps are a lazy part** (`nextParts.tsx`, chunk `kg-next`, 131,111 bytes, 22,610 gzipped), like n223's
  map, data flow and Data product page: `NextStepsView.tsx`, `nextSteps.ts`, `advancedStages.ts` and the notebook
  templates of `advancedStages.generated.ts` (the largest file of the editor). They are shown after a Create and on the
  Data product page; `lazyParts.preloadParts` fetches the chunk after the first paint with the others. The check's
  tiles on Decide (`proofStrip.tsx`, `proof.ts`) and the contexts the editor provides (`nextContexts.ts`) stay in the
  editor's chunk, so Decide looks as before.
- **Each file is named by its own content** (`[contenthash]`, a runtime chunk of its own, and named chunks for the UI
  and the worker). Before, one hash for the whole build renamed every file at every release, so a browser fetched all
  1.57 MB again after any change. Now a change to the editor's code renames only the editor's chunk and the 4 KB
  runtime: two builds that differ in one line of `nextParts.tsx` differed in exactly those two files. The server
  already sends hashed files as `immutable` for a year (`workload_host.py`); the development server keeps one hash per
  build for hot reload.

Looked at and left as is: the Fabric item icons inlined as `data:` URLs (about 44 KB in the editor's chunk) were put
there by ED1 so an output card's icon never waits for a second request; the mascot CSS of `cardMap.generated.ts`
(about 19 KB minified) is generated from the MCP cards' code and used on every page; `@fluentui/react-icons` is already
reduced to the icons used (about 17 KB of the vendor chunk).

## 2. Compression (KRUSGRAPH_PERF1)

The hosted editor's files and the engine's answers were sent without compression. With `KRUSGRAPH_PERF1=1` on the
server, a client that sends `Accept-Encoding: gzip` gets gzip for text files of 1 KB or more (`Vary: Accept-Encoding`);
the editor's files are compressed once and kept in memory while they are unchanged. The first load above is then
404,074 bytes on the wire instead of 1,567,597. Engine answers on the shop doubles (compact JSON, gzip level 6):

| Answer | bytes | gzip |
| --- | ---: | ---: |
| review | 14,346 | 3,041 |
| check | 14,899 | 2,872 |
| dry run, 8 outputs | 245,055 | 40,923 |
| Create step, semantic model | 12,374 | 3,976 |

Brotli is not used: the server image has no brotli module, and gzip needs none.

## 3. The engine's requests

`python3 tools/perf1_harness.py` runs the editor's order on the shop doubles: schemas, review, check, a dry run of
eight outputs and four Create steps (one output per request, as the editor sends them). Invented latencies: 0.2 s per
Fabric REST call, 1 s per SQL login, 0.3 s per SQL statement, 0.3 s per token exchange (cached per sign-in, as
`entra.OnBehalfOf` does). "wall" is the measured time with those sleeps; the counts are what each request sent.

| Request | before | after, switch off | after, `KRUSGRAPH_PERF1=1` |
| --- | --- | --- | --- |
| review | 7.7 s: rest 8, connect 2, query 12 | 5.8 s: rest 4, connect 1, query 12 | 4.8 s: rest 4, connect 0, query 12 |
| check | 8.8 s: rest 4, connect 1, query 23 | 7.0 s: rest 4, connect 1, query 17 | 5.8 s: rest 4, connect 3, query 21 |
| dry run, 8 outputs | 10.8 s: rest 13, connect 3, query 17 | 8.5 s: rest 12, connect 1, query 17 | 3.6 s: rest 12, connect 0, query 4 |
| Create step graphql | 6.6 s: rest 11, connect 1, query 11 | 6.5 s (same) | 2.2 s: rest 11, connect 0, query 0 |
| Create step semantic model | 12.5 s: rest 20, connect 3, query 17 | 12.5 s (same) | 4.3 s: rest 18, connect 0, query 1 |
| Create step report | 5.3 s: rest 5, connect 1, query 11 | 5.3 s (same) | 1.0 s: rest 5, connect 0, query 0 |
| Create step ontology | 6.1 s: rest 9, connect 1, query 11 | 6.1 s (same) | 1.8 s: rest 9, connect 0, query 0 |
| **the whole order (with schemas, 2.3 s)** | **60.2 s** | **54.0 s** | **25.8 s** |

Every answer is the same in the three runs (compared as JSON, with the times of day and confirm tokens left out), and
`tests/test_perf1.py` holds that for the review, the check, a dry run and a Create on the doubles.

What was repeated, and what changed:

**Always on (no switch; the answers are the same, only repeated reads are left out).** Inside one request of
`/schemas`, `/review`, `/check` or a dry run of `/build`:

- the source item is resolved once per workspace, source and sign-in (`perf1.source`). Before, a review resolved it
  three times: for its read, for the table-gap line (TBL1) and for that line's schema list. A lookup that fails, or an
  item without an SQL endpoint yet, is never kept, and each caller gets its own copy;
- one SQL connection serves the request's callers in turn (`perf1.connection`): a caller's `close()` gives it back and
  the next caller reuses it; all are closed when the request ends; two callers at the same time (the dry run's outputs
  run in threads) each get their own, as before. Before, the review's table-gap line logged in a second time;
- the check's counting goes through the call's memory of answers (`server._within_call`), so a key the plan already
  counted (F2) is not counted again by `evidence.validate` in the same call: 6 statements fewer on the shop.

A Create (`dry_run` false) is left as it was unless the switch is on.

**`KRUSGRAPH_PERF1=1` (off by default), because it changes what is sent to Fabric:**

- gzip (section 2);
- SQL connections kept between requests of the same sign-in (the key holds a hash of the SQL token, the endpoint and
  the database) for 60 s idle at most, 8 in all; a connection never given back by its caller is closed, never kept;
- the plan's reads kept between requests for 120 s: a review always reads afresh and keeps what it read; a build step
  (dry run or Create) of the same sign-in reuses it. Only answers from `INFORMATION_SCHEMA` (names and types) or made
  only of numbers are kept, never a row value; a DDL statement (Create views) forgets them for that endpoint;
- the check's counting statements sent ahead (`perf1.prefetched_validate`): a dry pass names the statements
  `evidence.validate` will most likely send (every key unique, every link holding), they run at most 4 at a time on
  this connection and three more, and `validate` then runs in its usual order with each answer from what came back
  (a statement that failed fails where it always did; one not foreseen is sent then). No statement starts after the
  call's time budget (`budget.py`, 45 s); `validate` then says "not checked (time)" where it always did.

What the switch costs, and why it is off by default: the check opens up to three more SQL connections and runs up to 4
statements at once on the endpoint (on the shop it sent 21 statements instead of 17, the dry pass having foreseen a few
that the real counts did not need); the progress line of a check ("3 of 7 keys and links counted") moves only once the
statements sent ahead are back; and a build step within 120 s of a review builds on what that review read, not on a
read of its own, so a table added to the lakehouse between the two is seen at the next review.

## 4. Looked at and left out

- **The R5 counting of each plan** (9 statements on the shop, in every review, check and build step) depends on the
  answers before it, so it is not sent ahead; with the switch, build steps reuse the review's answers instead.
- **Keeping plans or answers between requests without the switch**: `_hosted_plan` says that nothing is kept between
  calls, and the switch is where that changes.
- **The token exchanges**: already cached per sign-in and scope (`entra.OnBehalfOf`); a request after the first
  exchanges nothing.
- **The MCP tools** (`validate_plan` counts the plan's keys twice in the same way): they are not the editor's path and
  were left for a round of their own.
- **Reading OneLake's Files for CSN and the unused-objects lists at the same time as the SQL login**: about 0.4 s of
  invented waits per request; a change to `_connected`, which every tool uses, for a small part of the total.
