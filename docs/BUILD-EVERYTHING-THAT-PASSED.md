# Build everything that passed

Round ACC3: a screen in the Krusgraph item that reads and checks the source, says what will be built and what waits
for you, and builds with one press. The engine that decides what is built is part of the hosted Krusgraph service and
is not in this open-source repository. This repository has the screen and the seam `fabric_backend/build_all.py`, which
uses the engine when it is installed.

The feature needs two things on the server: the operator setting `KRUSGRAPH_BUILD_ALL=1` (off by default) and the
engine installed. Without either one, nothing changes:

- the route `POST /workload/v1/build-all` is not there;
- `/workload/v1/access` does not carry `build_all`, so the editor does not show the screen;
- `/build` refuses `only_passed`, and says plainly that the feature is not in this build;
- every other answer is byte for byte what it was (`tests/test_acc3_build_button.py` holds the digests).

## The screen

The screen is on the item's **Your data** page, above the source picker, and only when the engine says it has the
feature. It has:

- **How the source is chosen.** This is one choice on the same screen, and **Choose lakehouse** is the default.

  | Choice | `mode` | What you pick |
  | --- | --- | --- |
  | Choose lakehouse and schemas | `pick` | the lakehouse, and the schemas you tick |
  | Choose lakehouse | `lakehouse` | the lakehouse; Krusgraph chooses the schemas and says which |
  | Find the source for me | `auto` | nothing; Krusgraph looks in this workspace and says which source it chose |

  When the source or the schemas are not clear, the screen lists the candidates and asks. It never guesses.
- **Two ticks, off by default:** the ontology and the data agent. Each names the tenant settings it needs.
- **Automatic reading.** The engine starts reading as soon as the source, the choice or a tick changes. Reading only
  reads and checks: nothing is written in Fabric until the press.
- **The summary from the engine:**
  - what will be built;
  - **Waiting for you**: everything that is not built, with the reason;
  - what was accepted by default (passed the row check), apart from what a person accepted;
  - what runs after the press: the pipeline runs once, then the semantic model is refreshed, where the sign-in allows
    both;
  - the pre-check;
  - a line under the button, such as "6 items. 2 things wait for you and are not built."
- **The button, Build everything that passed.**
  - It is held back while the screen asks about the source or the schemas, and while a blocker stands (no permission,
    no capacity, no active plan).
  - When the build would be of little use, the button becomes the secondary **Build anyway**, and the screen says which
    step should come first.
  - **Review step by step instead** opens the usual review.

## The press

The press uses the item's usual Create, with the same cards, the same follow-up of the run and the same Fix and finish.
It sends these, as the engine showed them:

- the review file the engine marked;
- the source it read;
- the outputs, with their names;
- its dry run.

Every step of that Create sends `only_passed: true`. The server then leaves out of every plan what the engine holds
back, whatever the editor sends. A later Create from the step-by-step path is its own run and does not send it.

When that Create has ended, **Verify what was built** reads back by itself, once. Verify only reads.

Nothing deletes a Fabric item. A second press with the same plan builds nothing new.

## The review file and item.json

An acceptance the button gave is marked in `review.json` as `accepted_by: "default"`, with `accepted_how` (for
example "rule K2, counted 2026-12-14"). A person's acceptance carries no such field.

- A person's later decision on the item removes the mark.
- The mark stays only while the engine still allows it. Without the engine, the item goes back to proposed.
- `counts` gains `accepted_by_default` and `accepted_by_person` only when the default accepted something.
- The Markdown review and the summary say "accepted by default".

`item.json` keeps the last press as `built_with` (`by`, `mode`, `at`, and `run`, the Create it started). An item
never built this way is saved exactly as before.

## For an operator

| Setting | Default | |
| --- | --- | --- |
| `KRUSGRAPH_BUILD_ALL` | `0` | `1` turns the feature on when the engine is installed |
| `KRUSGRAPH_SAP_PACK` | unset | `off` ignores an installed private package (a check of the open-source build) |

`fabric_backend.build_all.error()` gives the reason when an installed engine could not be imported. The cause can be
a failed import or a contract version other than API 1; the build then runs without the engine.
