"""Which graph item's name counts as an ontology's (round ONTO5), used with KRUSGRAPH_ONTOLOGY_HONEST_CHECK on.

Off (the default), nothing here is called: verify_build.ontology_state looks for the ontology's name anywhere inside the
graph item's name, as before. That takes the graph of shop_ontology_2 for the graph of shop_ontology.

On, a graph item's name counts only when it is

- the ontology's name, or
- the ontology's name, one separator (SEPARATORS) and one known ending (SUFFIXES): shop_ontology_graph,

compared without letter case and without spaces at either end.

How Fabric names the graph of an ontology is not known. Microsoft Learn says where it is, never what it is called: "In
your workspace, open the graph model associated with your ontology" and "locate the graph model associated with your
ontology (preview) item" (https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-use-ontology-graph, page updated
2026-11-17, read 2026-12-25); the page for the old experience says "you automatically create a Graph in Microsoft
Fabric child item" and gives no name either
(https://learn.microsoft.com/en-us/fabric/iq/ontology/old-experience/how-to-view-entity-type-details, page updated
2026-09-29, read 2026-12-25). So the two forms above are a narrow guess, not a rule read from Fabric: the same name,
and the ending earlier rounds' test doubles used. A graph named in another way is then "none named after" the ontology,
which is "not checked" and claims nothing. The open question is in docs/LIVE-TEST.md (ONTO5).

Reads nothing from Fabric and no setting: the caller decides when to use it.
"""
from __future__ import annotations

SEPARATORS = ("_", "-", " ", ".")
SUFFIXES = ("graph", "graphmodel")


def _plain(value) -> str:
    return str(value or "").strip().casefold()


def is_graph_of(ontology_name, graph_name) -> bool:
    """True when `graph_name` is the ontology's name, or that name, a separator and a known ending."""
    name, graph = _plain(ontology_name), _plain(graph_name)
    if not name or not graph:
        return False
    if graph == name:
        return True
    return any(graph == f"{name}{sep}{end}" for sep in SEPARATORS for end in SUFFIXES)
