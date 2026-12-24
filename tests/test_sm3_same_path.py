"""SM3 (docs/SMOOTH/PLAN.md row 2): the same path in the Fabric editor as in the chat.

One test reads both surfaces: the Start Krusgraph card (fabric_backend/start_flow.py) and the Model editor
(workload/Workload/app/items/ModelItem/stepWords.ts). They name the same five steps, in the same words and order, and the
same default build: the pipeline (with its silver and gold notebooks), the semantic model and the data agent (U1: the
editor's suggested set holds them and more). The editor's e2e harness (workload/scripts/e2e/run.js, flow 26) clicks the
lazy path and fails above 4 clicks, and above 7 to Create the suggested set's 8 items (26b).
"""
from __future__ import annotations

import re
from pathlib import Path

from fabric_backend import start_flow

ROOT = Path(__file__).resolve().parents[1]
ITEM = ROOT / "workload" / "Workload" / "app" / "items" / "ModelItem"

# the editor's output kinds and the chat's create tools they stand for
KIND_TOOL = {"pipeline": "create_pipeline", "semantic_model": "create_semantic_model", "data_agent": "create_data_agent"}


def _ts_list(src: str, name: str) -> list[str]:
    m = re.search(rf"export const {name} = \[([^\]]*)\]", src)
    assert m, f"{name} not found in stepWords.ts"
    return re.findall(r'"([^"]+)"', m.group(1))


def test_the_chat_and_the_editor_name_the_same_five_steps():
    steps = (ITEM / "stepWords.ts").read_text()
    editor = _ts_list(steps, "STEP_WORDS")
    chat = [start_flow.SHORT[k] for k in start_flow.KEYS]
    assert editor == chat == ["Your data", "Check", "Decide", "Dry run", "Create"]
    # every label in the editor's step order is one of the five words, used once
    labels = re.findall(r"label: STEP_WORDS\[(\d)\]", steps)
    assert sorted(int(i) for i in labels) == [0, 1, 2, 3, 4]


def test_the_chat_and_the_editor_name_the_same_default_outputs():
    steps = (ITEM / "stepWords.ts").read_text()
    editor = _ts_list(steps, "DEFAULT_BUILD")
    assert [KIND_TOOL[k] for k in editor] == list(start_flow.SUGGESTED)
    # the chat's pipeline is silver and gold notebooks and the pipeline that runs them; the editor ticks them together
    assert _ts_list(steps, "PIPELINE_PARTS") == ["silver_notebook", "gold_views"]
    # U1 (backlog U-01, docs/WORKLOAD-UX-DESIGN.md 4.4): a new item in the editor starts with the suggested set, one
    # named list (the founder's decision, changed there): every output but the App. It holds the chat's default build, so
    # the chat's three are ticked in the editor too; the chat itself still suggests its three.
    suggested = _ts_list(steps, "SUGGESTED_SET")
    assert set(editor) | {"silver_notebook", "gold_views"} <= set(suggested)
    assert "rayfin_app" not in suggested
    words = (ITEM / "buildWords.ts").read_text()
    assert "STARTS_ON: string[] = [...SUGGESTED_SET]" in words
    assert 'k.kind === "graphql" && saved.length === 0' not in words          # no output is preticked on its own


def test_one_accept_all_and_no_request_to_copy_for_claude():
    views = (ITEM / "ModelItemViews.tsx").read_text()
    # U2 (backlog U-04): the one accept-all is Decide's primary, "Accept all 13 that passed", which also starts the dry run
    steps = (ITEM / "stepWords.ts").read_text()
    assert 'return n === 1 ? "Accept the one that passed" : `Accept all ${n} that passed`;' in steps
    assert "acceptAllTargets(props.review, true)" in views and "acceptAllTargets(props.review)" not in views
    assert "Accept all ({all})" not in views
    nxt = (ITEM / "nextSteps.ts").read_text()
    assert 'label: "Copy the request for Claude"' not in nxt
    assert "Ask Krusgraph in Claude for app_readiness" not in nxt


def test_choose_shows_the_three_defaults_and_folds_the_other_six():
    views = (ITEM / "ModelItemViews.tsx").read_text()
    assert "{main.map(card)}" in views and "{more.map(card)}" in views
    assert '<summary>More outputs{moreTicked ? ` (${moreTicked} ticked)` : ""}</summary>' in views
    kinds = re.findall(r'\{ kind: "([a-z_]+)", label:', (ITEM / "buildWords.ts").read_text())
    assert len(kinds) == 9 and len([k for k in kinds if k not in KIND_TOOL]) == 6


def test_the_check_runs_on_its_own_after_find_keys():
    editor = (ITEM / "ModelItemEditor.tsx").read_text()
    assert "onReview={() => plan(defRef.current, {}, true)}" in editor   # SC1: the definition as it is now, not as rendered
    assert "if (check && a.review) await checkRows(next);" in editor


def test_the_editor_e2e_counts_the_lazy_path_and_fails_above_four_clicks():
    run = (ROOT / "workload" / "scripts" / "e2e" / "run.js").read_text()
    assert "26 SM3: open to the dry run of pipeline + model + agent" in run
    assert 'expectTrue(clicks <= 4, `${clicks} clicks, more than 4`)' in run
    # U1: and on to Create of the suggested set's 8 items, which fails above 7 clicks (the backlog's acceptance test)
    assert "26b U1: open to Create of the suggested set (8 items)" in run
    assert 'expectTrue(clicks <= 7, `${clicks} clicks to Create 8 items, more than 7`)' in run
    assert '["390 px", { width: 390, height: 844 }]' in run
