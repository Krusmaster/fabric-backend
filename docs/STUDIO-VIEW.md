# The studio view (experimental)

Status: **experimental**, off by default and not linked from any page. No customer measurements exist for any part of it.

The studio view shows all the steps of one data product at once, as a numbered list of seven stages: Source, Plan,
Decisions, Dry runs, Built items, Read-back and Lineage. Each stage shows its state in words, a line of counts and the
one next step. It adds no rules and no numbers of its own: every word, count and step comes from one JSON file, the
studio state (`fabric_backend/studio_state.py`), which the server assembles from answers the engines already gave.

## The studio state, version 2 (built, experimental)

Round VL4a, 14 December 2026. `studio_state.build(..., version=2)` keeps every section of version 1 as it is and adds:

| Section | What it holds | From |
| --- | --- | --- |
| `stages` | Seven entries: the state (`status` and its word), a line of counts, and `next` (an action from a closed list, a label, whether it writes) or no next step and why | Fixed rules over the other sections |
| `built` | Per item Create made: the kind, the name, the Fabric type, the portal path | What Create answered |
| `verify` | Per item: read back as the dry run, differs (with what differs), or not checked (with why). Checked by rules, not by AI | `verify_build`'s lines |
| `drift` | Tables, columns, types, keys and links that changed since the plan, and the link checks that no longer hold | The review file's comparison with the previous one |
| `source_plan` | Per object: landed, partial (missing columns named) or missing; per requirement: ready, blocked, not counted or a question | The source plan (IN2, IN3) |
| `graph.nodes[].key.counted`, `rule_words`, `personal` | A key's counted rows, distinct values and empty values; each key's and link's rule in words; the columns that look like personal data, by name and rule, never with a value | The review file, the engine's rule texts, the personal-data rules |
| `dry_runs[].ref` | A reference and a digest of an item's definition, in place of the text | The session's dry run |

Version 1 stays the default and its output has not changed; a version 1 file still reads.

The states a stage can have: Not started, Proposed (not counted), Checked, Failed, Waits for you, Dry run ready, Built,
Read back as the dry run, Differs, Needs a permission, Started. A failed or differing stage always says why; a state
without a reason is refused when the state is built.

What is honest about it:

- `verify_build` does not read a data agent back today, so a built data agent's read-back says "not checked" with that
  reason. The silver and gold notebooks are read back with the pipeline that writes them.
- The dry run's difference is the action per item and the lines `verify_build` found different, not a line-by-line diff.
- Lineage and the source plan are shown when they are given; `/app` does not read either yet.
