"""Bearing tables and links of the plan (round GRAPH2d, 24 December 2026), behind the operator switch
KRUSGRAPH_CRITICAL_TABLES (off by default; off, every answer is byte for byte as before).

The relationship graph is read undirected: tables are vertices, each relationship is an edge, and two relationships
between the same pair of tables are two edges (a multigraph). Tarjan's low-link DFS finds, in one pass:

- articulation points ("bearing tables"): a table whose removal splits its part of the schema into more pieces;
- bridges ("bearing links"): a relationship whose removal splits it. A parallel relationship is never a bridge, and a
  self-reference (employees.manager_id -> employees) is never a bridge and never makes a table bearing;
- biconnected components (blocks): the maximal parts without a bearing table inside them.

The DFS is iterative (no recursion limit on 300+ tables) and visits tables and edges in sorted order, so the answer
is deterministic. Each bearing table and link carries what would be cut off: the pieces left, with table counts.

A second view, the fact x dimension matrix, follows the relationships' direction (many side -> one side) from each
fact table: which dimensions it reaches, the shortest path, and how many distinct paths there are. A dimension that
a fact reaches by more than one path is flagged: a filter on it can reach the fact two ways (role-playing dates,
a customer reached directly and through the order).

Mathematics, code and a worked example: docs/INFERENCE.md, "Bearing tables and links". Metadata only: no data queries, changes nothing.
"""
from __future__ import annotations

import os
from collections import deque

from . import graphs as _graphs
from .infer import Plan

SWITCH = "KRUSGRAPH_CRITICAL_TABLES"
_ON = {"1", "true", "yes", "on"}
FIRST = 10            # table names listed per piece
PATH_CAP = 1_000_000  # path counts above this read as the cap


def enabled() -> bool:
    return os.environ.get(SWITCH, "").strip().lower() in _ON


# ------------------------------------------------------------------ Tarjan, iterative ------------

def tarjan(nodes: list[str], links: list[tuple[str, str]]) -> dict:
    """Articulation points, bridges and blocks of an undirected multigraph. `links[i]` is edge i (u, v); a self-loop
    (u == v) is kept out of the DFS. Returns disc, low, size (DFS subtree sizes), order (DFS order), component of each
    node and its size, the bridges as edge ids, the articulation points with the DFS-order spans of the pieces they
    separate, and the blocks as sorted edge-id lists. O(|V| + |E|)."""
    adj: dict[str, list[tuple[str, int]]] = {v: [] for v in nodes}
    loops = []
    for i, (u, v) in enumerate(links):
        if u == v:
            loops.append(i)
            continue
        adj[u].append((v, i))
        adj[v].append((u, i))
    for v in adj:
        adj[v].sort()
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    size: dict[str, int] = {}
    comp: dict[str, str] = {}
    comp_size: dict[str, int] = {}
    order: list[str] = []
    bridges: list[int] = []
    pieces: dict[str, list[tuple[int, int]]] = {}       # articulation point -> [(start in order, size)]
    blocks: list[list[int]] = []
    for root in nodes:
        if root in disc:
            continue
        start = len(order)
        disc[root] = low[root] = len(order)
        order.append(root)
        size[root] = 1
        root_children: list[tuple[int, int]] = []
        stack = [(root, -1)]                              # (vertex, id of the edge we came by)
        it = {root: 0}
        estack: list[int] = []
        while stack:
            v, pe = stack[-1]
            if it[v] < len(adj[v]):
                w, eid = adj[v][it[v]]
                it[v] += 1
                if eid == pe:                             # skip only the edge we came by, not a parallel one
                    continue
                if w not in disc:
                    disc[w] = low[w] = len(order)
                    order.append(w)
                    size[w] = 1
                    it[w] = 0
                    estack.append(eid)
                    stack.append((w, eid))
                elif disc[w] < disc[v]:                   # a back edge to an ancestor (seen once, from below)
                    low[v] = min(low[v], disc[w])
                    estack.append(eid)
                continue
            stack.pop()
            if not stack:
                break
            u = stack[-1][0]
            low[u] = min(low[u], low[v])
            size[u] += size[v]
            if low[v] > disc[u]:
                bridges.append(pe)
            if low[v] >= disc[u]:                         # u separates v's subtree (u the root: only with two children)
                block = []
                while estack:
                    e = estack.pop()
                    block.append(e)
                    if e == pe:
                        break
                blocks.append(sorted(block))
                if u == root:
                    root_children.append((disc[v], size[v]))
                else:
                    pieces.setdefault(u, []).append((disc[v], size[v]))
        if len(root_children) >= 2:
            pieces[root] = root_children
        n = len(order) - start
        for v in order[start:]:
            comp[v] = root
        comp_size[root] = n
    return {"disc": disc, "low": low, "size": size, "order": order, "component": comp, "component_size": comp_size,
            "bridges": sorted(bridges), "pieces": pieces, "blocks": blocks, "self_loops": loops}


def _piece(names: list[str]) -> dict:
    names = sorted(names)
    return {"tables": len(names), "first": names[:FIRST]}


def _link(e: dict) -> str:
    return f"{e['source']}.{'+'.join(e['columns'])} -> {e['target']}"


def bearing(plan: Plan, es: list[dict] | None = None) -> dict:
    """Bearing tables (articulation points), bearing links (bridges) and blocks of the plan, each table and link with
    the pieces it would leave."""
    es = _graphs.edges(plan) if es is None else es
    nodes = sorted(t.name for t in plan.schema)
    known = set(nodes)
    es = [e for e in es if e["source"] in known and e["target"] in known]
    t = tarjan(nodes, [(e["source"], e["target"]) for e in es])
    order, comp, csize = t["order"], t["component"], t["component_size"]

    tables = []
    for v, spans in t["pieces"].items():
        parts = [order[s:s + n] for s, n in spans]
        taken = sum(n for _, n in spans)
        rest = csize[comp[v]] - 1 - taken
        if rest > 0:
            inside = {x for p in parts for x in p} | {v}
            parts.append([x for x in order if comp[x] == comp[v] and x not in inside])
        parts = sorted((_piece(p) for p in parts), key=lambda p: (-p["tables"], p["first"]))
        cut = csize[comp[v]] - 1 - parts[0]["tables"]
        tables.append({"table": v, "pieces": parts, "cut_off": cut,
                       "says": f"without {v}, the other {csize[comp[v]] - 1} tables of its connected part fall into {len(parts)} pieces "
                               f"({', '.join(str(p['tables']) for p in parts)} tables); {cut} table(s) are cut off from the largest piece"})
    tables.sort(key=lambda x: (-x["cut_off"], x["table"]))

    links = []
    for i in t["bridges"]:
        e = es[i]
        child = e["source"] if t["disc"][e["source"]] > t["disc"][e["target"]] else e["target"]
        s, n = t["disc"][child], t["size"][child]
        below = order[s:s + n]
        under = set(below)
        other = [x for x in order if comp[x] == comp[child] and x not in under]
        sides = sorted((_piece(below), _piece(other)), key=lambda p: (-p["tables"], p["first"]))
        links.append({"link": _link(e), "source": e["source"], "columns": e["columns"], "target": e["target"],
                      "rule": e["rule"], "sides": sides, "cut_off": sides[1]["tables"],
                      "says": f"without this link, {sides[1]['tables']} table(s) are cut off from the other {sides[0]['tables']}"})
    links.sort(key=lambda x: (-x["cut_off"], x["link"]))

    cyclic = []
    for b in t["blocks"]:
        members = sorted({x for i in b for x in (es[i]["source"], es[i]["target"])})
        if len(b) > 1:                                     # more than one relationship: a cycle or parallel links
            cyclic.append({"tables": members, "relationships": len(b)})
    cyclic.sort(key=lambda b: (-len(b["tables"]), b["tables"]))
    parts = sorted({comp[v] for v in nodes})
    return {"tables": tables, "links": links, "blocks": len(t["blocks"]), "blocks_with_cycles": cyclic,
            "connected_parts": len(parts), "self_references": [_link(es[i]) for i in t["self_loops"]],
            "isolated": sorted(v for v in nodes if csize[comp[v]] == 1)}


# ------------------------------------------------------------------ facts x dimensions -----------

def fact_dimensions(plan: Plan, roles: dict[str, dict], es: list[dict] | None = None) -> dict:
    """For each fact table, the dimensions it reaches along the relationships' direction, the shortest path (fewest
    relationships, ties by sorted names) and the number of distinct paths. Path counts are exact on the acyclic part;
    a directed cycle on the way is named and the count reads as at least."""
    es = _graphs.edges(plan) if es is None else es
    nodes = sorted(t.name for t in plan.schema)
    out: dict[str, list[dict]] = {v: [] for v in nodes}
    for e in es:
        if e["source"] in out and e["target"] in out and e["source"] != e["target"]:
            out[e["source"]].append(e)
    facts = [v for v in nodes if roles.get(v, {}).get("role") == "fact"]
    dims = [v for v in nodes if roles.get(v, {}).get("role") == "dimension"]
    dimset = set(dims)
    cells, multi, reached = [], [], set()
    for f in facts:
        # shortest paths: BFS over out-edges in sorted order
        prev: dict[str, dict | None] = {f: None}
        q = deque([f])
        while q:
            v = q.popleft()
            for e in out[v]:
                if e["target"] not in prev:
                    prev[e["target"]] = e
                    q.append(e["target"])
        # topological order of what f reaches, edges closing a directed cycle set aside (iterative DFS)
        post, state, back = [], {f: 1}, 0
        stack = [(f, 0)]
        while stack:
            v, i = stack[-1]
            if i < len(out[v]):
                stack[-1] = (v, i + 1)
                w = out[v][i]["target"]
                if w not in state:
                    state[w] = 1
                    stack.append((w, 0))
                elif state[w] == 1:
                    back += 1
                continue
            state[v] = 2
            post.append(v)
            stack.pop()
        rank = {v: k for k, v in enumerate(reversed(post))}
        count = {f: 1}
        for v in reversed(post):
            for e in out[v]:
                w = e["target"]
                if rank[w] > rank[v]:
                    count[w] = min(PATH_CAP, count.get(w, 0) + count[v])
        for d in dims:
            if d == f or d not in prev:
                continue
            steps, v = [], d
            while prev[v] is not None:
                steps.append(_link(prev[v]))
                v = prev[v]["source"]
            n = count.get(d, 1)
            cell = {"fact": f, "dimension": d, "path": steps[::-1], "hops": len(steps), "paths": n}
            if back:
                cell["through_cycle"] = True
            cells.append(cell)
            reached.add(d)
            if n > 1:
                multi.append({"fact": f, "dimension": d, "paths": n, "shortest": steps[::-1]})
    return {"facts": facts, "dimensions": dims, "cells": cells, "more_than_one_path": multi,
            "reached_by_no_fact": [d for d in dims if d not in reached and d in dimset]}


# ------------------------------------------------------------------ answers ----------------------

def analyze(plan: Plan, roles: dict[str, dict] | None = None, validation: dict | None = None,
            keep: set[str] | None = None, summary: bool = False) -> dict:
    """The `critical` block of analyze_schema: bearing tables and links, blocks, and the fact x dimension matrix.
    `keep` narrows what is listed (the graph is always the whole schema); `summary` lists the first ten of each."""
    es = _graphs.edges(plan, validation)
    if roles is None:
        nodes = sorted(t.name for t in plan.schema)
        _, _, und = _graphs._adjacency(plan, es)
        roles = _graphs.roles(plan, es, _graphs.betweenness(nodes, und))
    b = bearing(plan, es)
    m = fact_dimensions(plan, roles, es)

    def kept(*names) -> bool:
        return keep is None or any(n in keep for n in names)
    tables = [x for x in b["tables"] if kept(x["table"])]
    links = [x for x in b["links"] if kept(x["source"], x["target"])]
    cells = [c for c in m["cells"] if kept(c["fact"], c["dimension"])]
    multi = [c for c in m["more_than_one_path"] if kept(c["fact"], c["dimension"])]
    out = {
        "summary": (f"{len(b['tables'])} bearing table(s), {len(b['links'])} bearing link(s), {len(b['blocks_with_cycles'])} "
                    f"block(s) with a cycle, {b['connected_parts']} connected part(s); {len(m['facts'])} fact table(s) reach "
                    f"{len({c['dimension'] for c in m['cells']})} of {len(m['dimensions'])} dimension(s), "
                    f"{len(m['more_than_one_path'])} pair(s) by more than one path"),
        "bearing_tables": tables, "bearing_links": links,
        "blocks_with_cycles": b["blocks_with_cycles"], "self_references": b["self_references"], "isolated": b["isolated"],
        "fact_dimension": {"facts": m["facts"], "dimensions": m["dimensions"], "cells": cells,
                           "more_than_one_path": multi, "reached_by_no_fact": m["reached_by_no_fact"]},
        "note": ("Bearing table = articulation point, bearing link = bridge of the relationship graph read undirected "
                 "(Tarjan's low-link, one DFS); a parallel relationship or a self-reference is never a bridge. The matrix "
                 "follows each relationship from its many side to its one side. Metadata only. docs/INFERENCE.md."),
    }
    if summary:
        out["bearing_tables"] = [{"table": x["table"], "cut_off": x["cut_off"], "says": x["says"]} for x in tables[:FIRST]]
        out["bearing_links"] = [{"link": x["link"], "cut_off": x["cut_off"]} for x in links[:FIRST]]
        out["blocks_with_cycles"] = b["blocks_with_cycles"][:FIRST]
        out["fact_dimension"] = {"facts": len(m["facts"]), "dimensions": len(m["dimensions"]), "cells": len(cells),
                                 "more_than_one_path": multi[:FIRST], "reached_by_no_fact": m["reached_by_no_fact"][:FIRST]}
        out["listed"] = f"the first {FIRST} of each; detail=\"full\" lists them all"
    return out


def table_impact(plan: Plan, table: str, validation: dict | None = None) -> dict:
    """For lineage with table: what the schema graph loses if this table, or one of its links, goes."""
    es = _graphs.edges(plan, validation)
    lower = {t.name.lower(): t.name for t in plan.schema}
    if table.lower() not in lower:
        return {"table": table, "bearing": False, "says": f"{table!r} is not in the plan"}
    t = lower[table.lower()]
    b = bearing(plan, es)
    hit = next((x for x in b["tables"] if x["table"] == t), None)
    links = [x for x in b["links"] if t in (x["source"], x["target"])]
    out = {"table": t, "bearing": hit is not None,
           "says": hit["says"] if hit else f"without {t}, the other tables of its part stay connected",
           "pieces": hit["pieces"] if hit else [], "bearing_links": links}
    if links:
        out["says"] += f"; {len(links)} of its link(s) are bearing"
    return out
