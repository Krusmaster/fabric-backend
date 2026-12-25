"""What verify_build may say about an ontology's graph (round ONTO2), behind KRUSGRAPH_ONTOLOGY_HONEST_CHECK.

Off (the default), nothing changes: verify_build.ontology_state answers byte for byte as before.

On, two answers of the graph check change, and neither claims more than was read:

- A graph item whose name contains the ontology's name was "verified". That is a match on a name in the workspace's
  item list and nothing else, so it is "not checked", and the line says what was not read: which entity types and
  bindings that graph was built from.
- No graph item in the workspace was "differs" ("nothing can be asked of it yet"). Microsoft Learn says the graph is
  optional: "The graph isn't required, and Fabric doesn't materialize it without your input"
  (https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph, page updated 2026-11-17, read
  2026-12-25), and the overview says this "replaces the earlier framing that presented every ontology as having an
  automatically materialized instance graph" (https://learn.microsoft.com/en-us/fabric/iq/ontology/overview, updated
  2026-10-16, read 2026-12-25). So a missing graph is no difference from the dry run: it is "not checked", with that
  note, and it carries no fix, since nothing is broken.

The answer for an item list that could not be read stays as it is. Graph items exist but none carries the name (round
ONTO4): the state and the words stay, and only the fix changes. It said "Build the ontology's graph ... refresh its graph
(the item's own command); nothing else builds it", which Learn does not say: the graph is optional, and it is managed
from the ontology under Home > Manage > Graph, where it is materialized and refreshed ("Manage the projected entities
and relationships through Home > Manage > Graph in ontology"; "Refresh from ontology: Select Home > Manage > Graph",
https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph, page updated 2026-11-17, read
2026-12-25). The fix now says that (GRAPH_FIX below).
The comparison of the ontology's own definition with the dry run (entity types, keys, relationship types, bindings:
verify_build.compare_ontology) is another check on the same line and is untouched.

Reads nothing from Fabric: the caller hands in the workspace's item list. The setting is read at every call.
"""
from __future__ import annotations

from . import switches

SWITCH = "KRUSGRAPH_ONTOLOGY_HONEST_CHECK"
NOT_CHECKED = "not checked"                     # verify_build.NOT_CHECKED
LEARN_GRAPH = "https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph"
NAME_ONLY = "only the name was matched; the entity types and bindings that graph was built from were not read back"
OPTIONAL = ("The graph is optional: Fabric builds one only when a person chooses it in the ontology (Home > Manage > Graph), "
            "so a missing graph is not a difference from the dry run")


GRAPH_FIX = {"label": "Check the ontology's graph (optional)", "action": "open_ontology",
             "how": "The graph is optional. To see whether this ontology has one, open the ontology and choose Home > Manage > "
                    "Graph: there a graph is materialized from the entities a person picks, and refreshed under "
                    "Materialization status. An ontology without a graph still works."}


def on(environ=None) -> bool:
    return switches._on(SWITCH, environ)


def name_only(graph_name, limit: str) -> dict:
    """A graph item carries the ontology's name: said, and not counted as a check that passed."""
    return {"check": "graph", "state": NOT_CHECKED,
            "said": f"A graph item named {graph_name} exists beside the ontology: {NAME_ONLY}. {limit}"}


def no_graph(limit: str) -> dict:
    """No graph item in the workspace: not a difference, since the graph is optional."""
    return {"check": "graph", "state": NOT_CHECKED,
            "said": f"No graph item is in the workspace, so no graph was checked. {OPTIONAL}. {limit}"}


def others(said: str) -> dict:
    """Graph items exist, none carries the ontology's name: as before, with the fix that matches Learn (ONTO4)."""
    return {"check": "graph", "state": NOT_CHECKED, "fix": GRAPH_FIX, "said": said}
