"""Round ONTO5: which graph item verify_build takes for an ontology's, behind KRUSGRAPH_ONTOLOGY_HONEST_CHECK.

Off (the default): the ontology's name anywhere inside the graph item's name is a match, as before, so the graph of
shop_ontology_2 is taken for shop_ontology's. Every answer is as recorded from main before round ONTO2
(tests/fixtures/onto2/verify_off.json, compared with ONTO2's own `_shown`).

On: the graph item's name must be the ontology's name, or that name, one separator and a known ending
(fabric_backend/ontology_graph_name.py), without regard to letter case. How Fabric names the graph is not known
(Microsoft Learn gives no name; docs/LIVE-TEST.md, ONTO5), so anything else is "none named after" the ontology: not
checked, and no claim. Nothing here calls Fabric: the item lists are invented.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import test_onto2_honest_check as onto2

from test_n229_verify_build import fabric, rows  # noqa: F401  (the fixtures: a workspace holding what Create would send)

from fabric_backend import ontology_graph_name, ontology_honest
from fabric_backend import verify_build as vb

OFF = onto2.OFF
SWITCH = "KRUSGRAPH_ONTOLOGY_HONEST_CHECK"
LIMIT = "Judged from the workspace's item list; no documented call reads the graph's state."
SECOND = [{"type": "GraphModel", "displayName": "shop_ontology_2"}, {"type": "Lakehouse", "displayName": "demo_lh"}]
BOTH = [{"type": "GraphModel", "displayName": "shop_ontology_2"}, {"type": "GraphModel", "displayName": "shop_ontology"}]


def _graph(name: str, kind: str = "GraphModel") -> list:
    return [{"type": kind, "displayName": name}]


@pytest.fixture(autouse=True)
def _off_unless_asked(monkeypatch):
    monkeypatch.delenv(SWITCH, raising=False)
    monkeypatch.setenv(onto2.PLAIN, "0")         # APPDL1: on by default; the record holds the state's name as its word


@pytest.fixture
def honest(monkeypatch):
    monkeypatch.setenv(SWITCH, "1")


# ------------------------------------------------------------------ the rule ------------------------------------------

@pytest.mark.parametrize("graph", ["shop_ontology", "SHOP_ONTOLOGY", " Shop_Ontology ", "shop_ontology_graph", "shop_ontology-graph",
                                   "shop_ontology graph", "shop_ontology.graph", "Shop_Ontology_Graph", "shop_ontology_GraphModel"])
def test_the_name_or_the_name_and_a_known_ending_is_the_ontologys(graph):
    assert ontology_graph_name.is_graph_of("shop_ontology", graph)
    assert ontology_graph_name.is_graph_of("Shop_Ontology", graph)


@pytest.mark.parametrize("graph", ["shop_ontology_2", "shop_ontology_2_graph", "shop_ontology2", "my_shop_ontology", "shop_ontologygraph",
                                   "shop_ontology__graph", "shop_ontology_graph_2", "shop_ontology_copy", "shop", "", None])
def test_a_longer_or_another_name_is_not(graph):
    assert not ontology_graph_name.is_graph_of("shop_ontology", graph)


def test_an_empty_ontology_name_matches_nothing():
    assert not ontology_graph_name.is_graph_of("", "graph") and not ontology_graph_name.is_graph_of(None, "")


# ------------------------------------------------------------------ on -------------------------------------------------

def test_on_shop_ontology_does_not_match_the_graph_of_shop_ontology_2(honest):
    s = vb.ontology_state("shop_ontology", SECOND)
    assert s["check"] == "graph" and s["state"] == "not checked" and s["fix"] == ontology_honest.GRAPH_FIX
    assert s["said"] == ("The workspace has 1 graph item(s), none named after shop_ontology: whether one of them is this ontology's "
                         f"is not known. {LIMIT}")
    assert "shop_ontology_2" not in s["said"] and "exists beside the ontology" not in s["said"]
    # the second ontology still finds its own graph
    assert vb.ontology_state("shop_ontology_2", SECOND)["said"].startswith("A graph item named shop_ontology_2 exists beside the ontology: only the name was matched;")


def test_on_the_exact_name_is_taken_also_when_a_longer_name_comes_first(honest):
    s = vb.ontology_state("shop_ontology", BOTH)
    assert s["state"] == "not checked" and "fix" not in s
    assert s["said"] == f"A graph item named shop_ontology exists beside the ontology: {ontology_honest.NAME_ONLY}. {LIMIT}"


@pytest.mark.parametrize("graph", ["shop_ontology", "shop_ontology_graph"])
def test_on_an_exact_name_matches(honest, graph):
    s = vb.ontology_state("shop_ontology", _graph(graph))
    assert s == ontology_honest.name_only(graph, LIMIT) and "fix" not in s


@pytest.mark.parametrize("ontology,graph,kind", [("shop_ontology", "SHOP_ONTOLOGY", "Graph"), ("Shop_Ontology", "shop_ontology", "graphmodel"),
                                                  ("shop_ontology", "Shop_Ontology_Graph", "GraphModel")])
def test_on_letter_case_does_not_matter(honest, ontology, graph, kind):
    s = vb.ontology_state(ontology, _graph(graph, kind))
    assert s == ontology_honest.name_only(graph, LIMIT)


def test_on_the_answers_of_onto2_and_onto4_are_as_they_were(honest):
    """ONTO2's item lists hold only exact names and names with the known ending, so nothing of ONTO2 or ONTO4 moves."""
    now = onto2._shown()
    for key in ("named", "named_other_case"):
        assert now["states"][key] == ontology_honest.name_only(onto2.LISTS[key][0]["displayName"], LIMIT)
    assert now["states"]["other"]["fix"] == ontology_honest.GRAPH_FIX
    assert now["answer"]["counts"] == {"verified": 1, "differs": 1, "not_checked": 3, "items": 5}


def test_on_the_tool_does_not_take_the_second_ontologys_graph(fabric, honest):  # noqa: F811
    fabric.items.append({"id": "gr-2", "displayName": "shop_ontology_2", "type": "GraphModel"})
    out = onto2.n229.verify({"ontology": "shop_ontology"})
    ln = out["lines"][0]
    assert ln["state"] == "not checked" and "none named after shop_ontology" in ln["said"] and "exists beside" not in ln["said"]
    assert out["fixes"] == [{"item": "shop_ontology", **ontology_honest.GRAPH_FIX}]
    onto2._adds_up(out)


# ------------------------------------------------------------------ off: as before ------------------------------------

def test_off_every_answer_is_as_recorded_from_main():
    assert not ontology_honest.on()
    assert onto2._shown() == OFF
    assert json.dumps(onto2._shown(), sort_keys=True) == json.dumps(OFF, sort_keys=True)


@pytest.mark.parametrize("value", ["", "0", "false", "off", "no"])
def test_off_a_name_inside_a_longer_name_still_matches_as_before(monkeypatch, value):
    if value:
        monkeypatch.setenv(SWITCH, value)
    s = vb.ontology_state("shop_ontology", SECOND)
    # the recorded answer for a matched name, with this graph's name in it: the old match on a part of the name
    assert s == json.loads(json.dumps(OFF["states"]["named"]).replace("shop_ontology_graph", "shop_ontology_2"))
    assert s == {"check": "graph", "state": "verified", "said": f"A graph item named shop_ontology_2 exists beside the ontology. {LIMIT}"}
    assert vb.ontology_state("shop_ontology", BOTH)["said"].startswith("A graph item named shop_ontology_2 exists")


def test_off_the_new_module_is_not_read(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("ontology_graph_name was used with the switch off")
    monkeypatch.setattr(ontology_graph_name, "is_graph_of", boom)
    assert onto2._shown() == OFF
    assert vb.ontology_state("shop_ontology", SECOND)["state"] == "verified"


def test_the_fixture_is_the_one_onto2_recorded():
    path = Path(__file__).resolve().parent / "fixtures" / "onto2" / "verify_off.json"
    assert json.loads(path.read_text(encoding="utf-8")) == OFF
