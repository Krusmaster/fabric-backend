# Pipeline care in /app: when the pipeline's code breaks over time

Round LC1, 20 December 2026. The caretaker in `/app` (`fabric_backend/guided_care.py`, the "Since last time" report)
now looks after the code of the pipeline it built. When a run fails or the source changes under the plan, it says what
is wrong, quotes Fabric's own error text, and proposes a change to the pipeline's notebooks through "Update the build
in place". The update's dry run shows each notebook's change against the notebook in Fabric now. Nothing is written
until you confirm the names. This is level 0 of [LIFECYCLE-DESIGN.md](LIFECYCLE-DESIGN.md) section 4: suggest only.

No AI model. Each issue comes from one fixed rule (CC1 to CC9) applied to what the report already reads as you: the
last pipeline run (`run_results`), the source now compared with the plan (`drift.snapshot_diff`) and the plan's own
snapshot. The code is `fabric_backend/care_code.py`. Nothing runs on a schedule, and Krusgraph keeps no token: the
report is read while you have `/app` open.

## The rules

| Rule | Recognised by | Class (section 2) | Fix |
| --- | --- | --- | --- |
| CC1 | A column in the plan that the source no longer has. Red when it is part of the table's key or a failed run names it | `schema_drift.dropped_column` | Update in place |
| CC2 | In one table, exactly one column gone and one new, of the same type: said as a likely rename, never assumed to be one | `schema_drift.dropped_column` | Update in place; a measure, visual or API field that used the old name is a person's change |
| CC3 | A column in the source that the plan does not have | `schema_drift.added_column` | Update in place |
| CC4 | A column of another type, widening or not by a fixed table (a larger integer, float to double, date to timestamp, anything to text); or a run that failed on a cast | `schema_drift.retyped_column` | Update in place; for a narrowing change a person looks at the rows first |
| CC5 | A table in the plan that the source no longer has | `schema_drift.dropped_table` | Update in place: the table leaves the plan and every item built from it |
| CC6 | A run that failed on a table or a column that is not there, while the source still matches the plan: the notebook looks in the wrong place, or was changed outside Krusgraph | `failed_run` | Update in place |
| CC7 | A run that failed on an import its Spark environment lacks | `failed_run` | Update in place: Krusgraph's notebooks import only what Fabric's Spark runtime has |
| CC8 | A run the pipeline's own drift step stopped before anything was written | `failed_run` | Update in place from the source now |
| CC9 | A run that failed because the capacity was paused or busy | `capacity_limit` | No change to the code: a person resumes the capacity or waits, then runs the pipeline once |

The category of a failed run is `run_results.classify`, a heuristic on Fabric's text (the first catalog entry whose
pattern occurs in it). LC1 adds three entries to that catalog: `drift_stopped`, `column_not_found` and `cast_failed`
([RUN-RESULTS.md](RUN-RESULTS.md)). A failed run that matches none of CC6 to CC9 is not a code issue here; the
report's pipeline section still says it with Fabric's text.

## What you see

- **The report's "Pipeline code" card**, under the four parts. Each issue: its rule and how bad it is ("Breaks the
  run", "Worth a look", "Noted"), the problem in plain words, "Fabric says:" with Fabric's text as it came (cut at 300
  characters; a quoted value after the word "value", as a cast error names it, is masked, so no row value is shown), and
  the fix.
- **The order of the proposals.** When the latest run failed on something the update mends (an issue of CC1 to CC8
  that quotes the failed run), "Update the build in place" comes first and "Run the pipeline once" after it, because a re-run of the same
  code fails the same way. On a capacity limit the run stays first, and its reason says that the code needs no change.
- **The update's dry run** says "What this update mends, by rules" and, on the pipeline's card, "Show the change against
  Fabric now": per notebook (silver, gold, check) the lines added and removed against the notebook of that name in the
  build's workspace, as a unified diff of the code cells (Fabric's markers and metadata blocks left out, as
  `verify_build` compares them; at most 120 lines shown, the rest counted). A notebook whose code would not change says
  so: then the update changes no line of it, and the cause is outside the code.
- **After Create.** The update is written only after the confirm dialog, as every Create. Krusgraph does not say the
  fix worked when it is written. The next report reads the pipeline's runs: "No run of the pipeline has started since",
  "the fix held in that run" (a run that started after the update succeeded) or "failed again". From round LC2 this
  is read from the approval in the Lifecycle record, so it outlives the session (below).
- **Rejected proposals** are listed under the card ("Rejected: CC3 on …") and are not proposed again while their
  evidence is the same. A drift that consists only of rejected changes no longer proposes Update in place on its own.

## The Lifecycle view

Round LC2, 20 December 2026. "Open the Lifecycle view" on the "Pipeline code" card opens one card with the product's
proposals over time and what was decided about them (`fabric_backend/lifecycle.py`; the actions `lifecycle`, `reject`,
`undo_preview`, `undo_confirm` and `versions` of `/app/api/care`).

- **Where this record is kept.** The first section says where: "Kept in your Fabric: the Files of the lakehouse …,
  next to the health table", or "Not kept in your Fabric: …" with the reason, and then the record lasts for this
  session only. The choice, its limits and its permissions are in
  [LIFECYCLE-DESIGN.md](LIFECYCLE-DESIGN.md) section 5.5.
- **Proposals over time.** Each proposal with its state (Open, Approved, Rejected, Undone), its rule (CC1 to CC9), the
  catalogue's issue class and policy, the evidence (a fingerprint of the rule, the class, the object and Fabric's text),
  Fabric's own text, and the fix. Open proposals come first, then decided ones, newest first. A rejected proposal whose
  evidence changed is open again and says so; an undone one that the report still finds is open again.
- **Approve…** opens the dry run of Update the build in place, with each notebook's change against Fabric now, as in
  LC1. Its Create dialog asks for a reason, required here, and writes nothing until you confirm. After Create the
  approval is recorded with a version of each notebook the update rewrote: before (read from Fabric just before the
  write) and after (the code sent). The update mends every open proposal whose fix is the update at once, since it
  rebuilds the notebooks from the source now.
- **Reject…** asks for a reason (required, at most 300 characters) and records it after you confirm. The same proposal
  (same rule, class and object) is not proposed again until its evidence changes. Rejecting writes nothing to the
  pipeline.
- **Undo…** on an approval or undo with a version before: a dry run first, with each notebook's change from the code
  in Fabric now back to the code before the approval, and a note when a notebook changed after the approval. Nothing is
  written until you confirm the names; then each notebook's definition is updated in place (never deleted) and the undo
  is recorded with its own versions.
- **Versions.** Every version, labelled with its notebook, before or after, and the approval's time; choose any two
  and "Show the difference" gives a unified diff of the code (at most 160 lines shown, the rest counted).
- **Audit log.** Each entry: who (display name, else the Entra object id), what, when (UTC), the rules, the reason,
  and for an approval whether the fix held, read from the pipeline's runs since.

## The Lifecycle tab in the Krusgraph item

Round LC3, 21 December 2026. In the Fabric item, the ribbon's **Lifecycle** action (shown once something is built)
opens the same record as /app's Lifecycle view, with the same rules. The server side is `/workload/v1/lifecycle` in
`fabric_backend/workload_api.py`; the tab is `workload/Workload/app/items/ModelItem/LifecycleView.tsx`.

- The tab reads the product from the item's definition, as you, and reads Fabric's state again on each open. It says
  "Nothing is written to Fabric until you confirm."
- **Where this record is kept**, **Proposals over time**, **Versions** and **Audit log** are as in /app above.
- **Approve…** shows the dry run with each notebook's change; "Confirm and write" stays off until you give a reason.
  Then each notebook is updated in place and the approval is recorded with its versions.
- **Reject…** asks for a reason (required) and a confirm, as in /app. **Undo…** shows its dry run first, takes a
  reason if you give one, and writes only after you confirm. Undo covers notebooks only and deletes nothing.
- A product built in /app and the same source built as an item share one record (one key from the workspace's id,
  [LIFECYCLE-DESIGN.md](LIFECYCLE-DESIGN.md) section 5.5).
- Without the Azure Storage permission the tab shows what is missing and the steps in Entra, and says that the record
  is then kept in Krusgraph's server memory for you and this item only, for two hours at most.
- Who did something is taken from your sign-in, never from what the page sends. A dry run or an undo prepared by one
  person cannot be confirmed by another, nor in another item.

## What it never does

- Write anything without your confirm, run a pipeline without its own preview and confirm, or delete anything. The
  Lifecycle record's files are created once and never overwritten or deleted.
- Run on a schedule, or keep a token after you close `/app`.
- Rename a column in a measure, a report or an app; change a value in a row; or grant a permission.
- Say that a fix succeeded before a later run shows it.

## Limits

- The categories are a heuristic on Fabric's text; several causes can share one text.
- CC2's rename is a guess by a fixed rule (one gone, one new, same type, one table), said as one.
- The change shown is the code the dry run would write against the notebook in Fabric now. The pipeline's own
  definition (its activities) is not shown as a diff; verify_build compares it after Create.
- Undo writes back notebooks only: not the pipeline's activities, the semantic model or the plan.
- The Lifecycle record needs the delegated permission Azure Storage: user_impersonation and write access to the
  lakehouse's Files; without them it lasts for the session only, and the view says so.
- Tested with test doubles only (`tests/test_lc1_pipeline_care.py`, `tests/test_lc1_care_browser.py`,
  `tests/test_lc2_lifecycle.py`, `tests/test_lc2_lifecycle_browser.py`, with an in-memory OneLake); not run against a
  live workspace or OneLake.
