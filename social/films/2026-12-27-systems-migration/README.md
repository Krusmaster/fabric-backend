# Films: migration, one customer across systems, and systems with their routes into Fabric

2026-12-27, round FILMSYS1. Three explainer films, each in 16:9 (YouTube, the website) and 9:16 (Shorts, TikTok).
English, no voice: on-screen text with synthesized music and sound. Staged here only: nothing is uploaded, posted or
put on the website. That waits for the maintainer's decision.

| File | Format | Length |
| --- | --- | --- |
| `krusgraph-migration-16x9.mp4` | 1920x1080, 25 fps, H.264, AAC | 84.0 s |
| `krusgraph-migration-9x16.mp4` | 1080x1920 | 36.8 s |
| `krusgraph-one-customer-16x9.mp4` | 1920x1080 | 87.0 s |
| `krusgraph-one-customer-9x16.mp4` | 1080x1920 | 37.4 s |
| `krusgraph-systems-16x9.mp4` | 1920x1080 | 89.0 s |
| `krusgraph-systems-9x16.mp4` | 1080x1920 | 37.8 s |

- Every claim is in the repository on `main` on 27 December 2026; the sources are listed per film below. What sits behind
  an operator switch says so on screen, and every film ends with "Not yet tried live" where that applies
  (`docs/LIVE-TEST.md`).
- The style follows the December films: one calm surface (#FBF8F5), white cards, sage green for the solution, coral only
  in the one problem scene at the start, Fredoka and Nunito, and the site's own mascots (`fabric_backend/static/mascots.js`,
  unchanged): Onto guides, Thinker at the one decision, Builder only where something is built, none in a problem scene.
- No vendor logos and no Microsoft icons: `fabric_backend/static/fabric-icons/README.md` keeps Microsoft's Fabric icons
  out of films and social posts, and the other vendors' brand rules have not been read. Product names are plain text.
- Invented names only ("Kilo Foods", from the multi-system demo). No synthetic-data label on screen.
- No claims about time, speed or savings, and none of the words the repository's text rules leave out.

## Voice

None. The series this follows used an ElevenLabs voice, which spends paid credits for every new line; this round
generates no paid voice. A voice-over would need the maintainer's yes, an ElevenLabs key for the session (or an approved
Azure Speech set-up) and a script per film; the on-screen texts below can serve as that script, and the scene times are
fixed in `source/films.js`, so a voice track could be mixed in afterwards without changing the picture.

## 1. From Snowflake or Azure Databricks to Fabric, through Krusgraph

**YouTube title:** From Snowflake or Azure Databricks to Microsoft Fabric: count the keys before you trust them

**YouTube description:**

> Declared primary and foreign keys in Snowflake standard tables and in Azure Databricks are not enforced, so after a
> move to Microsoft Fabric nobody knows whether they hold. This film shows the flow: the data lands in OneLake with
> Microsoft's own tools (mirroring, Copy job, OneLake shortcuts), Krusgraph reads the metadata export and the landed rows,
> counts every declared key, compares before and after and writes the migration report. After a dry run and your yes,
> it builds the API for GraphQL, the semantic model, the Fabric IQ ontology (preview), the data agent and new data
> products such as Customer 360 and quote to cash.
>
> The migration tools sit behind an operator switch and have not yet been tried live on Snowflake, Azure Databricks or
> Fabric. Krusgraph is independent and not affiliated with Microsoft, Snowflake or Databricks.
>
> Docs: https://krusgraph.com/docs

**Chapters:**

```
0:00 Declared is not enforced
0:14 Land it with Microsoft's tools
0:30 Count every declared key, before and after
0:46 The migration report and a dry run
1:00 Built from the same plan
```

**Short (9:16) title:** Declared keys: do they hold? #Shorts

**What it shows (16:9):** the title; the problem (coral): Azure Databricks keys are informational only, Snowflake
standard-table keys are optional and not enforced; primary systems, Snowflake and Azure Databricks land in OneLake by
mirroring, Copy job or OneLake shortcuts, set up by a person, and Krusgraph does not move the rows; Krusgraph reads the
metadata export and the landed rows; the sample export's counts (3 of 4 declared keys unique, 1 of 3 declared links
without orphans); before and after (order_lines 6 to 5 rows, quantity 12 to 11, events with no count after); the
migration report; a dry run and a typed "Yes, create them."; the items built from the same plan (API for GraphQL,
semantic model, report, Fabric IQ ontology marked preview, views, notebooks and a pipeline, data agent); Customer 360 and
quote to cash behind an operator switch; the end card. The 9:16 version is a cut of the same steps.

**Sources:** `docs/MIGRATE-DATABRICKS-SNOWFLAKE.md` (sections 3 and 4: the Databricks constraints page on Learn, the
Microsoft routes, the sample's measured counts), `docs/SNOWFLAKE.md` (not enforced on standard tables),
`docs/DATA-PRODUCTS-ACROSS-SYSTEMS.md`, `docs/LIVE-TEST.md` (MIGHOST1, MIGKEYS1, MIGREP1, MIGSEM1, XDP1). The flow is the
one drawn in round MIGFLOW1 (pull request #689, not yet merged); every step in it is already on `main`.

## 2. One customer, many systems

**YouTube title:** One customer, many systems: match on keys, not names (Microsoft Fabric)

**YouTube description:**

> The same company sits in your ERP, your CRM, your service desk and your files, under different keys. Joining on the
> name alone joins the wrong companies too. This film shows how Krusgraph finds the same customer across systems once
> they are in Microsoft Fabric: rule M0 (a declared key that holds the other system's customer number), rule M1 (the same
> VAT id or organisation number, with check digits counted first), names and web domains only as review items, and a
> person who accepts each link. From the accepted links: one customer_key, Customer 360 and quote to cash, never summed
> across systems.
>
> Check digits, Customer 360 and quote to cash sit behind operator switches and have not yet been tried live. Krusgraph is
> independent and not affiliated with Microsoft or the systems shown.
>
> Docs: https://krusgraph.com/docs

**Chapters:**

```
0:00 A name is not a key
0:14 Land in OneLake, match on keys first
0:32 Check digits, then a person accepts the link
0:48 One customer_key and Customer 360
1:05 Quote to cash, never summed across systems
```

**Short (9:16) title:** Same customer, four systems? #Shorts

**What it shows (16:9):** the title; the problem (coral): "Kilo Foods AB" in Sweden and "Kilo Foods Ltd" in the United
Kingdom share a name and are two companies; ERP (SAP, Business Central), CRM (Dataverse, Salesforce), service desk
(Zendesk) and files (Excel, CSV) land in OneLake by Microsoft's routes; rules M0 and M1, names and domains for review;
a placeholder organisation number whose check digit fails is a finding, never a match (behind an operator switch); a
person accepts an M1 link; orders, invoices, cases and Zendesk tickets under one customer_key; `gold.customer_360`;
quote to cash (`gold.q2c_won`, `gold.q2c_ordered`, `gold.q2c_invoiced`) with a row link only where an accepted link
joins the documents; no measure adds across systems; the end card.

**Sources:** `docs/MULTI-SYSTEM-DEMO.md` (M0, M1, M5 and review rules, Kilo Foods), `docs/ID-CHECKS.md` (IDCHK1,
`KRUSGRAPH_ID_CHECKS`, the 556000-0002 trap), `docs/DATA-PRODUCTS-ACROSS-SYSTEMS.md` (XDP1, `KRUSGRAPH_CROSS_PRODUCTS`),
`docs/SERVICE-DESKS.md` (SVC1, `KRUSGRAPH_SERVICE_DESKS`), `docs/XSYS1-DESIGN.md` (XL1), `fabric_backend/sources/*.json`
(the routes), `docs/LIVE-TEST.md`.

## 3. Systems and integration options

**YouTube title:** Your systems into Microsoft Fabric: ERP, CRM, service desks, files and data platforms

**YouTube description:**

> Every system names its keys its own way. Before Krusgraph sees your tables in Microsoft Fabric it can already know
> three things about a known system: a knowledge pack (keys and links), a source card (the route into Fabric, from
> Microsoft Learn) and a customer master for the match across systems. This film walks through SAP, Business Central,
> Dynamics 365 Finance and Supply Chain, Fortnox, Dataverse, Salesforce, HubSpot, Zendesk, ServiceNow, SQL Server,
> Excel and CSV files, Snowflake and Azure Databricks, and what can be built from them: from one system the API for
> GraphQL, semantic model, report, Fabric IQ ontology (preview), views, notebooks, pipeline, data agent and drift
> monitor; across systems Customer 360 and quote to cash.
>
> Service desks, Customer 360 and the migration tools sit behind operator switches. Not yet tried live end to end.
> Krusgraph is independent and not affiliated with Microsoft or the systems shown.
>
> Docs: https://krusgraph.com/docs

**Chapters:**

```
0:00 Every system names its keys its own way
0:13 Packs, source cards and ERP
0:31 CRM and service desks
0:49 Databases, files, data platforms and what you can build
1:07 With other systems, and what is coming
```

**Short (9:16) title:** Which system is it? #Shorts

**What it shows (16:9):** the title; the problem (coral): customer keys named five ways (`KNA1.KUNNR`, `Account.Id`,
`account.accountid`, `organizations.id`, `customers.CustomerNumber`); pack, source card and customer master; per family a
table of the route into Fabric as each source card on `main` gives it and what Krusgraph has (pack, card); the items
from any one system; the shared customer to Customer 360 and quote to cash; what is coming (one docs page per system,
in review; the ingest plan tool, experimental, behind an operator switch); the end card.

**Coming:** the Systems part of the docs (round SYSDOC1, pull request #691) is not merged, so this film is built from
`main` (`fabric_backend/sources/*.json`, `fabric_backend/packs/`, `docs/INGEST-PLAN.md`, `docs/SERVICE-DESKS.md`,
`docs/MIGRATE-DATABRICKS-SNOWFLAKE.md`) and says "in review, not yet published" for the pages. CAS genesisWorld, which
that pull request adds, is not in the film.

## Rebuild and check

From this folder: `bash source/build.sh` (all six) or `bash source/build.sh migration wide`. Needs node with Playwright
(Chromium; `KG_PLAYWRIGHT` names its folder if it is not on the module path), ffmpeg and python3 with numpy. The
frames are piped straight into ffmpeg; nothing else is written.

- `node source/render.js FILM FMT audit 0.25`: text outside the margins (and outside the 9:16 safe band, y 220 to
  1500, and the right rail), overlaps, text under 35 px (16:9) or 44 px (9:16), overflow, a mascot over text or a card.
  All six report 0 findings.
- `node source/render.js FILM FMT texts`: every on-screen text, scene by scene.
- `node source/render.js FILM FMT stills DIR 3,12`: PNG frames.

`source/engine.js` draws, `source/films.js` holds the six scene lists, `source/sound.py` synthesizes the music from the
scene times (after `social/films/2026-12-05-vis1-source/sound.py`), `source/render.js` plays it in Chromium.
