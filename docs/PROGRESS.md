# Progress of a long call (`KRUSGRAPH_PROGRESS`)

2026-12-26, rounds MCPERR1 and FOLLOW1. An operator switch, off by default. Off, every answer and the tool listing are as
before, and no progress is sent.

## What is sent

With `KRUSGRAPH_PROGRESS=1` on the server, a call whose request carries a `progressToken` gets
`notifications/progress` through the python-sdk's `Context.report_progress` (MCP specification, basic/utilities/progress).
A request without a token gets none, and nothing else changes. Progress only goes up; a step that would not raise it is
left out. The messages hold step names and counts, never a row value or a name from the data.

`validate_plan` reports after each counted key or relationship: "<n> of <total> keys and relationships counted".

The creating tools report the same four main steps, out of a total of 4:

| Step | Message | When |
|---|---|---|
| 1 | plan read | the plan (or, for `create_report`, the semantic model's definition) has been read |
| 2 | definition built | what the write would send is ready; a dry run ends here |
| 3 | sending to Fabric | right before the first write |
| 4 | Fabric answered | Fabric answered the write (a success, a refusal or a timeout) |

| Tool | Since |
|---|---|
| `create_backend`, `create_semantic_model` | MCPERR1 |
| `create_ontology` | MCPERR1 (steps 3 and 4), FOLLOW1 (steps 1 and 2) |
| `create_report`, `create_data_agent`, `create_silver_notebook`, `create_gold_views`, `create_pipeline`, `create_drift_monitor`, `publish_catalog` | FOLLOW1 |

A tool that writes several items (`create_pipeline`, `create_drift_monitor`) reports step 3 before the first item and
step 4 after the last, or when a step fails. `create_semantic_model` with `refresh=true` on an existing model reports
steps 3 and 4 around the refresh. `publish_catalog` reports step 3 only once its own guard (its `confirm` and the
workspace allow list) lets the writes go. With confirmed writes on ([CONFIRM-WRITES.md](CONFIRM-WRITES.md)), the dry run
the server makes before the write reports steps 1 and 2 once; the write then goes on from step 3.

## Where it lives

`fabric_backend/tool_result.py` (`create_step`, `report`, `registered`); tests in `tests/test_mcperr1_is_error_progress.py`
and `tests/test_follow1_confirm_progress.py`.

## Not tried live

Unit-tested with the python-sdk's in-process client and the recorded Fabric doubles of `tests/golden_support.py`. Not
run against Fabric and not seen in an MCP client that shows progress ([LIVE-TEST.md](LIVE-TEST.md)).
