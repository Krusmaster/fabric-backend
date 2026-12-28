"""Round ONTO2: what verify_build says about an ontology's graph, behind KRUSGRAPH_ONTOLOGY_HONEST_CHECK.

Off (the default): the graph check, the item's line and the answer's summary and counts are byte for byte as before the
round. tests/fixtures/onto2/verify_off.json was recorded from origin/main's fabric_backend/verify_build.py (commit
41d93602, before this round's change) with `_shown` below.

On: a graph item matched on its name alone is "not checked" (it was "verified"), and no graph item at all is "not
checked" with the note that the graph is optional (it was "differs"). The counts add up to the number of items either
way. No golden file changes. Nothing here calls Fabric: the workspace is the test double of test_n229_verify_build.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import test_n229_verify_build as n229
from test_n229_verify_build import fabric, rows  # noqa: F401  (the fixtures: a workspace holding what Create would send)

from fabric_backend import ontology_honest, switches
from fabric_backend import verify_build as vb

TESTS = Path(__file__).resolve().parent
OFF = json.loads((TESTS / "fixtures" / "onto2" / "verify_off.json").read_text(encoding="utf-8"))
SWITCH = "KRUSGRAPH_ONTOLOGY_HONEST_CHECK"
PLAIN = "KRUSGRAPH_PLAIN_STATES"            # round WORD2's setting: shown words only

SAME = {"differences": [], "checked": {"entity_types": 7, "relationship_types": 6}}
CHANGED = {"differences": [{"what": "key", "said": "Entity type Orders has the key order_id in the dry run and none in Fabric."}],
           "checked": {"entity_types": 7}}
LISTS = {
    "unread": RuntimeError("boom"),
    "named": [{"type": "GraphModel", "displayName": "shop_ontology_graph"}, {"type": "Lakehouse", "displayName": "demo_lh"}],
    "named_other_case": [{"type": "Graph", "displayName": "SHOP_ONTOLOGY"}],
    "other": [{"type": "GraphModel", "displayName": "wind"}, {"type": "graph", "displayName": "mill"}],
    "none": [{"type": "Lakehouse", "displayName": "demo_lh"}],
    "empty": [],
}


def _shown(v=vb) -> dict:
    """The graph check for each kind of item list, the ontology's line with it, and one answer over five items."""
    states = {k: v.ontology_state("shop_ontology", items) for k, items in LISTS.items()}
    lines = {k: v.line("ontology", "shop_ontology", SAME, state_check=s) for k, s in states.items()}
    answer = v.result([v.line("semantic_model", "shop_model", {"differences": [], "checked": {"tables": 7}}),
                       v.line("ontology", "a_ontology", SAME, state_check=v.ontology_state("a_ontology", [{"type": "GraphModel", "displayName": "a_ontology"}])),
                       v.line("ontology", "b_ontology", SAME, state_check=v.ontology_state("b_ontology", [])),
                       v.line("ontology", "c_ontology", SAME, state_check=v.ontology_state("c_ontology", LISTS["other"])),
                       v.line("ontology", "d_ontology", CHANGED, state_check=v.ontology_state("d_ontology", []))], None)
    return json.loads(json.dumps({"states": states, "lines": lines, "answer": answer}))


@pytest.fixture(autouse=True)
def _off_unless_asked(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)
    monkeypatch.setenv(PLAIN, "0")               # APPDL1: on by default; the record holds the state's name as its word


@pytest.fixture
def honest(monkeypatch):
    monkeypatch.setenv(SWITCH, "1")


def _adds_up(out: dict) -> None:
    c = out["counts"]
    assert c["verified"] + c["differs"] + c["not_checked"] == c["items"] == len(out["lines"])
    for key, state in (("verified", "verified"), ("differs", "differs"), ("not_checked", "not checked")):
        assert c[key] == sum(1 for ln in out["lines"] if ln["state"] == state)
    assert out["result_lines"] == [ln["said"] for ln in out["lines"]]
    assert out["fixes"] == [{"item": ln["item"], **ln["fix"]} for ln in out["lines"] if ln.get("fix")]


# ------------------------------------------------------------------ off: as before ------------------------------------

def test_off_is_the_default_and_every_answer_is_as_recorded_from_main():
    assert not ontology_honest.on() and not ontology_honest.on({}) and not ontology_honest.on({SWITCH: "0"})
    assert _shown() == OFF
    assert json.dumps(_shown(), sort_keys=True) == json.dumps(OFF, sort_keys=True)


@pytest.mark.parametrize("value", ["", "0", "false", "off", "no"])
def test_a_value_that_is_not_on_changes_nothing(monkeypatch, value):
    monkeypatch.setenv(SWITCH, value)
    assert _shown() == OFF


def test_off_the_two_answers_this_round_is_about_are_the_old_ones():
    assert OFF["states"]["named"]["state"] == "verified" and OFF["states"]["none"]["state"] == "differs"
    assert "nothing can be asked of it yet" in OFF["states"]["none"]["said"]
    assert OFF["answer"]["summary"] == "5 items: 2 verified, 2 differ, 1 not checked."
    _adds_up(OFF["answer"])


def test_off_the_tool_answers_as_before(fabric):  # noqa: F811
    out = n229.verify({"ontology": "shop_ontology"})
    ln = out["lines"][0]
    assert ln["state"] == "differs" and ln["said"].endswith(
        "No graph item is in the workspace: the ontology's graph does not look built, so nothing can be asked of it yet. "
        "Judged from the workspace's item list; no documented call reads the graph's state. Fix: Build the ontology's graph.")
    assert out["summary"] == "1 item: 0 verified, 1 differs, 0 not checked."
    fabric.items.append({"id": "gr-1", "displayName": "shop_ontology", "type": "GraphModel"})
    out = n229.verify({"ontology": "shop_ontology"})
    assert out["lines"][0]["state"] == "verified" and out["summary"] == "1 item: 1 verified, 0 differ, 0 not checked."


# ------------------------------------------------------------------ on -------------------------------------------------

@pytest.mark.parametrize("value", ["1", "true", "YES", " on "])
def test_the_setting_is_read_at_every_call(monkeypatch, value):
    assert vb.ontology_state("x", [])["state"] == "differs"
    monkeypatch.setenv(SWITCH, value)
    assert ontology_honest.on() and vb.ontology_state("x", [])["state"] == "not checked"
    monkeypatch.delenv(SWITCH)
    assert vb.ontology_state("x", [])["state"] == "differs"


@pytest.mark.parametrize("key", ["named", "named_other_case"])
def test_on_a_graph_matched_by_name_is_not_checked_and_says_only_the_name_was_matched(honest, key):
    s = vb.ontology_state("shop_ontology", LISTS[key])
    name = LISTS[key][0]["displayName"]
    assert s["check"] == "graph" and s["state"] == "not checked" and "fix" not in s
    assert s["said"] == (f"A graph item named {name} exists beside the ontology: only the name was matched; the entity types and "
                         "bindings that graph was built from were not read back. Judged from the workspace's item list; no documented "
                         "call reads the graph's state.")
    assert "verified" not in s["said"]


@pytest.mark.parametrize("key", ["none", "empty"])
def test_on_no_graph_is_not_checked_with_the_note_that_the_graph_is_optional(honest, key):
    s = vb.ontology_state("shop_ontology", LISTS[key])
    assert s["check"] == "graph" and s["state"] == "not checked"
    assert "fix" not in s                               # an optional graph that is not there is nothing to mend
    assert s["said"] == ("No graph item is in the workspace, so no graph was checked. The graph is optional: Fabric builds one only "
                         "when a person chooses it in the ontology (Home > Manage > Graph), so a missing graph is not a difference "
                         "from the dry run. Judged from the workspace's item list; no documented call reads the graph's state.")
    assert "nothing can be asked" not in s["said"] and "does not look built" not in s["said"]


def test_on_the_two_other_answers_stay_as_they_are(honest):
    now = _shown()
    assert now["states"]["unread"] == OFF["states"]["unread"] and now["lines"]["unread"] == OFF["lines"]["unread"]
    # ONTO4: graph items without the name keep their state and words; only the fix is the one Learn describes
    other = {k: v for k, v in now["states"]["other"].items() if k != "fix"}
    assert other == {k: v for k, v in OFF["states"]["other"].items() if k != "fix"}
    assert now["states"]["other"]["fix"] == ontology_honest.GRAPH_FIX != OFF["states"]["other"]["fix"] == vb.GRAPH_FIX
    assert now["lines"]["other"]["said"] == OFF["lines"]["other"]["said"].replace(
        "Fix: " + vb.GRAPH_FIX["label"] + ".", "Fix: " + ontology_honest.GRAPH_FIX["label"] + ".")
    assert now["states"]["other"]["state"] == now["states"]["unread"]["state"] == "not checked"


def test_on_the_line_keeps_the_definition_check_and_is_not_checked_overall(honest):
    ln = vb.line("ontology", "shop_ontology", SAME, state_check=vb.ontology_state("shop_ontology", LISTS["named"]))
    assert ln["state"] == "not checked" and ln["checked"] == SAME["checked"] and "fix" not in ln
    assert ln["said"].startswith("shop_ontology (ontology): not checked. Definition as the dry run (7 entity types, 6 relationship types compared). "
                                 "A graph item named shop_ontology_graph exists beside the ontology: only the name was matched;")
    # a real difference in the definition is still a difference, whatever the graph check says
    ln = vb.line("ontology", "shop_ontology", CHANGED, state_check=vb.ontology_state("shop_ontology", []))
    assert ln["state"] == "differs" and ln["differences_total"] == 1 and "The graph is optional" in ln["said"]


def test_on_the_summary_and_the_counts_add_up(honest):
    out = _shown()["answer"]
    _adds_up(out)
    assert [ln["state"] for ln in out["lines"]] == ["verified", "not checked", "not checked", "not checked", "differs"]
    assert out["counts"] == {"verified": 1, "differs": 1, "not_checked": 3, "items": 5}
    assert out["summary"] == "5 items: 1 verified, 1 differs, 3 not checked."
    # the one fix left is the unchanged answer's (graph items exist, none carries the name); the optional graph asks for none
    assert out["fixes"] == [{"item": "c_ontology", **ontology_honest.GRAPH_FIX}]       # ONTO4: the fix as Learn says it
    # off, the same five items: one moved from verified and one from differs to not checked, and nothing else moved
    off = OFF["answer"]["counts"]
    assert (off["verified"] - 1, off["differs"] - 1, off["not_checked"] + 2, off["items"]) == (1, 1, 3, 5)


def test_on_the_tool_says_it_end_to_end(fabric, honest):  # noqa: F811
    out = n229.verify({"ontology": "shop_ontology", "semantic_model": "shop_model"})
    onto = n229.line(out, "shop_ontology")
    assert onto["state"] == "not checked" and onto["state_check"]["state"] == "not checked" and "fix" not in onto
    assert "Definition as the dry run" in onto["said"] and "The graph is optional" in onto["said"]
    assert n229.line(out, "shop_model")["state"] == "verified"
    assert out["summary"].startswith("2 items: 1 verified, 0 differ, 1 not checked.") and out["fixes"] == []
    _adds_up(out)
    fabric.items.append({"id": "gr-1", "displayName": "shop_ontology", "type": "GraphModel"})
    out = n229.verify({"ontology": "shop_ontology"})
    assert out["lines"][0]["state"] == "not checked" and "only the name was matched" in out["lines"][0]["said"]
    assert out["summary"] == "1 item: 0 verified, 0 differ, 1 not checked." and out["counts"]["not_checked"] == 1
    _adds_up(out)


def test_with_word2s_plain_states_on_too_the_counts_still_add_up(monkeypatch, honest):
    """WORD2 (KRUSGRAPH_PLAIN_STATES) changes the shown word for "verified" only; this round changes which state the
    graph check gives. Together: the states and counts are this round's, in either wording of the summary."""
    monkeypatch.delenv(PLAIN)                    # the default
    out = _shown()["answer"]
    _adds_up(out)
    assert out["counts"] == {"verified": 1, "differs": 1, "not_checked": 3, "items": 5}
    assert switches.plain_states() and out["summary"] == "5 items: 1 matches the dry run, 1 differs, 3 not checked."
    assert out["lines"][0]["said"].startswith("shop_model (semantic model): matches the dry run. ")
    for ln in out["lines"][1:4]:
        assert ln["said"].split(": ", 1)[1].startswith("not checked. ") and "matches the dry run" not in ln["said"]
    monkeypatch.delenv(SWITCH)
    monkeypatch.setenv(PLAIN, "0")
    assert _shown() == OFF


# ------------------------------------------------------------------ the texts ------------------------------------------

def test_the_switch_and_what_was_not_run_live_are_documented():
    root = TESTS.parent
    ops = (root / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    assert f"`{SWITCH}=1`" in ops and "off by default" in ops[ops.index("ONTO2"):ops.index("ONTO2") + 200]
    assert "ONTO2 (25 December 2026, unit-tested only" in (root / "docs" / "LIVE-TEST.md").read_text(encoding="utf-8")
    assert ontology_honest.SWITCH == SWITCH and ontology_honest.NOT_CHECKED == vb.NOT_CHECKED


def test_the_docs_page_says_the_graph_is_optional_and_cites_learn():
    docs = (TESTS.parent / "fabric_backend" / "page_templates" / "DOCS.md").read_text(encoding="utf-8")
    assert "refresh its graph); until a graph exists" not in docs
    i = docs.index("The ontology's graph is optional")
    para = docs[i:i + 1200]
    assert ontology_honest.LEARN_GRAPH in para and "read 25 December 2026" in para and f"`{SWITCH}=1`" in para
