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
  "the fix held in that run" (a run that started after the update succeeded) or "failed again". The record is kept for
  your session only.

## What it never does

- Write anything without your confirm, run a pipeline without its own preview and confirm, or delete anything.
- Run on a schedule, or keep a token after you close `/app`.
- Rename a column in a measure, a report or an app; change a value in a row; or grant a permission.
- Say that a fix succeeded before a later run shows it.

## Limits

- The categories are a heuristic on Fabric's text; several causes can share one text.
- CC2's rename is a guess by a fixed rule (one gone, one new, same type, one table), said as one.
- The change shown is the code the dry run would write against the notebook in Fabric now. The pipeline's own
  definition (its activities) is not shown as a diff; verify_build compares it after Create.
- Tested with test doubles only (`tests/test_lc1_pipeline_care.py`, `tests/test_lc1_care_browser.py`); not run against
  a live workspace.
