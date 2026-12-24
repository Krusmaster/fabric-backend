2026-12-05, round FV5. DRAFT film script for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5 "Fika": manus

**Language: English**, like FV2–FV4 (PR #158), with two Swedish words that carry the joke: "Fika." in scene 6 and
"Lagom." as the very last word. Silent film with on-screen text and a synthesized sound, 9:16, 35.5 s.

**The idea (the founder's).** Someone at the order desk of an invented company, Alpha AB, who is not technical, wants to see
which customer (from the CRM) was promised which delivery date (from the ERP). He asks in a chat for a Power BI report.
Krusgraph finds the tables, checks the link, shows a dry run with the names, he says "Yes, build", goes for a fika, and
when he is back the pipeline, the semantic model (his data product) and the report are there.

## Scenes in short

| # | Time | On screen |
| --- | --- | --- |
| 1 | 0.0–3.6 s | "Alpha AB, order desk. Which customer was promised which date?" Two neutral boxes: CRM (customers), ERP (orders, promised delivery dates) |
| 2 | 3.6–7.0 s | "Both are already in Fabric." "Mirrored or loaded there by your team. Krusgraph reads them in Fabric; it does not fetch from the CRM or the ERP." Three tables drop into one lakehouse, `sales_lh` |
| 3 | 7.0–11.4 s | "Just ask." Typed and sent: "A Power BI report: customer, order, promised delivery date." |
| 4 | 11.4–17.2 s | "It finds the tables." Replies: "Found in sales_lh: customers, sales_orders, order_lines." "Each order links to its customer by customer_id. Checked on the rows." Your data, Check, Decide ticked |
| 5 | 17.2–22.6 s | "Dry run first." "Nothing is created yet. With your yes, it creates:" Pipeline `alpha_orders` (runs once), Semantic model "Alpha orders", Power BI report "Promised dates". Buttons Change names / **Yes, build**; he taps Yes |
| 6 | 22.6–26.0 s | "Fika." A coffee cup. "Meanwhile, Krusgraph builds in your Fabric workspace, with your own sign-in." |
| 7 | 26.0–31.0 s | "Back. Done." Data pipeline (created, ran once), Semantic model (your data product), Power BI report, each ticked; the report: Customer / Order / Promised for Beta AB, Gamma AB, Delta AB (invented). "Read back and compared with the dry run." |
| 8 | 31.0–35.5 s | Logo, "Krusgraph", "Ask. Check the names. Say yes.", krusgraph.com, fine print, "Just enough clicks." and last **"Lagom."** |

Fine print (scene 8): "Demo on synthetic data; Alpha AB and its customers are invented. Krusgraph is independent and
not affiliated with Microsoft."

## What backs each claim (checked in the repository on 5 December 2026)

| Claim in the film | Backed by |
| --- | --- |
| The tables are already in Fabric; Krusgraph does not fetch from the CRM or ERP | README and the server's instructions: Krusgraph reads tables in Fabric (lakehouse, warehouse, SQL database, mirrored database) |
| "It finds the tables" | `start` reads the sources itself and suggests one by name rules (SM5, `docs/SMOOTH/PLAN.md`) |
| "Each order links to its customer by customer_id. Checked on the rows." | `plan_backend` infers keys and relationships by fixed rules; `validate_plan` counts them on the rows. Both "Tested end to end" in `fabric_backend/tool_status.py` |
| Your data, Check, Decide; Dry run before anything is created | The guided path's five steps (SM2); every creating tool answers with a dry run and changes Fabric only with `dry_run=false` after the person's yes |
| "Pipeline, runs once" | `create_pipeline` creates three notebooks and a pipeline; it runs only with `run_once` and the confirm code of its dry run ("Tried live") |
| Semantic model, Power BI report | `create_semantic_model` ("Tried live", created live 29 October 2026); `create_report` binds a report to the model ("Tried live", the page with visuals 7 November 2026) |
| "Read back and compared with the dry run." | `verify_build` reads back what was built and compares it with the dry run, by rules ("Tried live") |
| "with your own sign-in" | Krusgraph runs with the signed-in user's own Microsoft sign-in and permissions |

No time, number, saving or comparison is claimed. No logos: every icon is drawn for the film (as in FV2), the Krusgraph
mark and mascots are our own. No real person, customer or employer.

## What the founder approves

1. **One lakehouse, not two sources.** The film shows the CRM and ERP tables in one lakehouse (`sales_lh`), where the
   order carries the customer's id, so the link is an ordinary inferred relationship. Matching two separate sources
   (`docs/SMOOTH/COMBINE-SOURCES.md`) is built in part, but its combined semantic model still answers `not_yet`, so
   the film does not show that case. Is that framing right for the order desk story?
2. **The report picture is illustrative.** `create_report` lays out its page by rules (cards, a column chart by month,
   a bar chart and a table on the model's measures and columns); the film shows only a table with customer, order and
   promised date. Keep, or redraw as the real page.
3. **"Fika" is not a time.** The pipeline's run takes as long as Spark takes in the user's workspace; the film says no
   duration. Is the fika joke acceptable as it stands?
4. **"Ran once".** The film shows the pipeline run once on the same yes (the dry run says "runs once"). The full chain
   (pipeline run, then model, then report, then the read-back) has not been filmed on a real workspace; each tool is
   "Tried live" on its own.
5. Watch and listen on a phone (nobody has listened to the sound yet; it was only measured).
6. The English wording, and "Lagom." as the closing word.

File: `krusgraph-fv5-fika-9x16.mp4`, sha256 `e3d5abc22a3cfd2e48c0915f5ccf56f5dcd081e80f9add60d5b7b966eb54369c`.
