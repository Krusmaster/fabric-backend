"""The smallest join tree over three or more tables (round GRAPH2a, docs/INFERENCE.md "More than two tables").

join_path answers for two tables. With `tables=[...]` (KRUSGRAPH_JOIN_TREE=1; off by default, and off the tools are
byte for byte as before) the question is a set of tables K, the terminals, and the answer is the cheapest tree in the
plan's relationship graph that connects all of them. The tree may pass through tables nobody named (Steiner tables):
customers and products meet in orders and order_items. This is the Steiner tree problem in graphs.

- Edge cost: the same as graphs.safest_path, cost = 1 / certainty per rule (graphs.certainty), over plan.relationships.
  Costs are kept as integers in units of 1/10 000 (graphs.edges rounds them to four decimals), so equal trees compare
  equal exactly. Only when the terminals are not connected over the key joins are the conditional links of
  plan.extended walked too, each at its cost plus CONDITIONAL_EXTRA, marked, with its condition in the SQL's ON.
- Exact (Dreyfus-Wagner) when at most EXACT_TERMINALS tables are asked and at most EXACT_TABLES tables can lie on a
  tree no dearer than the approximate one (a table v can only be on an optimal tree when every terminal is within that
  cost of v; the others are dropped first). Otherwise the 2-approximation (Kou, Markowsky and Berman): the shortest-path
  metric closure on K, its minimum spanning tree, each closure edge replaced by its shortest path, a spanning tree of
  that, and leaves outside K cut off. The answer says which was used and why.
- Ties. Exact: every other tree of the same cost is looked for by leaving out each edge of the first tree in turn (any
  other optimal tree lacks at least one of its edges). The trees found are ordered by: no repeated rows (a grain
  exists), then the words of `role`, then fewer conditional links, then the sorted list of the tree's links by name.
  Equally cheap links between the same two tables (sold-to and payer) are ordered by `role`, then by name, and listed.
- Grain and doubled rows (paths.fan_out on a whole tree): orient each link many -> one. The tree repeats no row of a
  table r when every link, walked away from r, goes many -> one; then r is the grain (one result row per r row) and r
  is unique. Without such an r some table is the one side of two links of the tree, and the rows of the tables on
  either side are joined to each other through it: `fan_out` names it and the branches. Every table with amount
  columns says whether its rows can repeat in this join.

Pure Python, no data read, deterministic.
"""
from __future__ import annotations

import heapq
import os
from itertools import combinations

from .dialects import TSQL, Dialect
from .infer import Plan, PlanInputError, Relationship

ENV = "KRUSGRAPH_JOIN_TREE"
_ON = {"1", "true", "yes", "on"}
EXACT_TERMINALS = 8          # Dreyfus-Wagner up to this many tables asked ...
EXACT_TABLES = 300           # ... over at most this many tables that can lie on the tree
MAX_TERMINALS = 30           # more than this: the question is to be split
PAIRS_UP_TO = 8              # the fan-out check per pair of asked tables up to this many tables; beyond, from the first
CONDITIONAL_EXTRA = 2.0      # added to a conditional link's cost, so that a key join of the same length goes first
UNIT = 10_000                # costs in integers of 1/UNIT
INF = float("inf")


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(ENV, "").strip().lower() in _ON


# ------------------------------------------------------------------ the graph --------------------------------------

def _int(cost: float) -> int:
    return round(cost * UNIT)


def _key(r: Relationship) -> tuple:
    return (r.source, r.target, tuple(r.source_cols), tuple(r.target_cols))


class Graph:
    """Tables as nodes 0..n-1 in name order; one link per pair of tables (the cheapest, then by role, then by name)."""

    def __init__(self, plan: Plan, verified: set, conditional: bool, role_words: list[str], roles: dict):
        from .graphs import certainty
        from .paths import _role_of, _role_score, is_conditional, CLIENT_COLUMNS
        from .infer import _words
        from .prefixed_names import field
        self.names = sorted(t.name for t in plan.schema)
        self.index = {t: i for i, t in enumerate(self.names)}
        rels = list(plan.relationships) + (list(getattr(plan, "extended", None) or []) if conditional else [])
        by_pair: dict[tuple[int, int], list] = {}
        for r in rels:
            if r.source not in self.index or r.target not in self.index or r.source == r.target:
                continue
            w = certainty(r, verified)
            c = round(1 / w, 4) + (CONDITIONAL_EXTRA if is_conditional(r) else 0.0)
            feats = set()
            for col in r.source_cols:
                if field(col).lower() not in CLIENT_COLUMNS:
                    feats.update(_words(field(col)))
            feats.update(_words(_role_of(r, roles)))
            score = _role_score(role_words, feats - {"id", "key", "no", "nr"})[0] if role_words else 0
            a, b = sorted((self.index[r.source], self.index[r.target]))
            by_pair.setdefault((a, b), []).append((_int(c), -score, _key(r), r, w))
        self.adj: list[list[tuple[int, int]]] = [[] for _ in self.names]
        self.edges: list[dict] = []
        self.parallel: dict[int, list[Relationship]] = {}         # edge id -> other links as cheap that role did not set apart
        for (a, b), cands in sorted(by_pair.items()):
            cands.sort(key=lambda x: (x[0], x[1], x[2]))
            best = cands[0]
            eid = len(self.edges)
            self.edges.append({"a": a, "b": b, "cost": best[0], "rel": best[3], "certainty": best[4]})
            same = [x[3] for x in cands[1:] if x[0] == best[0] and x[1] == best[1]]
            if same:
                self.parallel[eid] = same
            self.adj[a].append((b, eid))
            self.adj[b].append((a, eid))
        for lst in self.adj:
            lst.sort()

    def other(self, eid: int, v: int) -> int:
        e = self.edges[eid]
        return e["b"] if e["a"] == v else e["a"]

    def dijkstra(self, sources: dict[int, int], allowed: set[int] | None = None, banned: int | None = None):
        """Multi-source Dijkstra from {node: start distance}; ties by node index, strict improvement only."""
        dist = [INF] * len(self.names)
        back: list[tuple | None] = [None] * len(self.names)
        heap = []
        for v, d in sources.items():
            if d < dist[v]:
                dist[v] = d
                back[v] = None
        for v in sorted(sources):
            if dist[v] < INF:
                heapq.heappush(heap, (dist[v], v))
        done = [False] * len(self.names)
        while heap:
            d, v = heapq.heappop(heap)
            if done[v] or d > dist[v]:
                continue
            done[v] = True
            for w, eid in self.adj[v]:
                if eid == banned or (allowed is not None and w not in allowed):
                    continue
                nd = d + self.edges[eid]["cost"]
                if nd < dist[w]:
                    dist[w] = nd
                    back[w] = (v, eid)
                    heapq.heappush(heap, (nd, w))
        return dist, back


def _path_edges(back, v: int) -> list[int]:
    out = []
    while back[v] is not None:
        u, eid = back[v]
        out.append(eid)
        v = u
    return out


# ------------------------------------------------------------------ Dreyfus-Wagner ---------------------------------

def dreyfus_wagner(g: Graph, terms: list[int], allowed: set[int] | None = None, banned: int | None = None):
    """(cost, edge ids) of a cheapest tree connecting `terms`, or (INF, []) when none. S[X][v] is the cheapest tree
    connecting the terminals in X and the node v; X runs over subsets of all terminals but the last, q, and the answer
    is S[all][q]. For |X| >= 2 the split at v, min over X' of S[X'][v] + S[X \\ X'][v], is the start of a Dijkstra that
    adds min over u of that value at u plus the distance from u to v (the recurrence's first minimum)."""
    k = len(terms)
    if k == 1:
        return 0, []
    q, rest = terms[-1], terms[:-1]
    m = len(rest)
    full = (1 << m) - 1
    n = len(g.names)
    S: list = [None] * (full + 1)
    split: list = [None] * (full + 1)          # split[X][v] = X' or None, before the Dijkstra
    back: list = [None] * (full + 1)
    for i, t in enumerate(rest):
        S[1 << i], back[1 << i] = g.dijkstra({t: 0}, allowed, banned)
    nodes = sorted(allowed) if allowed is not None else range(n)
    for X in range(1, full + 1):
        if X & (X - 1) == 0:
            continue
        low = X & -X
        best = [INF] * n
        how: list = [None] * n
        subs = []
        sub = (X - 1) & X
        while sub:
            if sub & low:                      # each unordered split once: the part with the lowest terminal
                subs.append(sub)
            sub = (sub - 1) & X
        subs.sort()
        for v in nodes:
            b, h = INF, None
            for s1 in subs:
                val = S[s1][v] + S[X ^ s1][v]
                if val < b:
                    b, h = val, s1
            best[v], how[v] = b, h
        S[X], back[X] = g.dijkstra({v: best[v] for v in nodes if best[v] < INF}, allowed, banned)
        split[X] = how
    cost = S[full][q]
    if cost == INF:
        return INF, []
    used: set[int] = set()

    def rebuild(X: int, v: int) -> None:
        while back[X][v] is not None:          # walk the Dijkstra part back to where it started
            u, eid = back[X][v]
            used.add(eid)
            v = u
        if X & (X - 1) == 0:
            return                              # v is the terminal of X
        s1 = split[X][v]
        rebuild(s1, v)
        rebuild(X ^ s1, v)
    rebuild(full, q)
    assert sum(g.edges[e]["cost"] for e in used) == cost, "Dreyfus-Wagner rebuilt a tree of another cost"
    return cost, sorted(used)


# ------------------------------------------------------------------ the 2-approximation -----------------------------

def _spanning(g: Graph, eids, keep: set[int] | None = None) -> list[int]:
    """Kruskal over the given edge ids, cheapest first, then by name."""
    parent: dict[int, int] = {}

    def find(x: int) -> int:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    out = []
    for eid in sorted(eids, key=lambda e: (g.edges[e]["cost"], _key(g.edges[e]["rel"]))):
        a, b = find(g.edges[eid]["a"]), find(g.edges[eid]["b"])
        if a != b:
            parent[a] = b
            out.append(eid)
    return out


def _prune(g: Graph, eids: list[int], terms: set[int]) -> list[int]:
    """Cut off leaves that are not terminals until none is left."""
    eids = set(eids)
    while True:
        deg: dict[int, list[int]] = {}
        for e in eids:
            deg.setdefault(g.edges[e]["a"], []).append(e)
            deg.setdefault(g.edges[e]["b"], []).append(e)
        cut = {es[0] for v, es in deg.items() if len(es) == 1 and v not in terms}
        if not cut:
            return sorted(eids)
        eids -= cut


def kmb(g: Graph, terms: list[int], dists: dict[int, tuple]) -> tuple[int, list[int]]:
    """Kou-Markowsky-Berman: MST of the metric closure on the terminals, each closure edge as its shortest path, a
    spanning tree of the union, non-terminal leaves cut. At most 2(1 - 1/l) times the cheapest, l its leaves."""
    pairs = sorted(((dists[a][0][b], g.names[a], g.names[b], a, b) for a, b in combinations(sorted(terms), 2)))
    parent = {t: t for t in terms}

    def find(x: int) -> int:
        while parent[x] != x:
            x = parent[x]
        return x
    union: set[int] = set()
    for d, _, _, a, b in pairs:
        if d == INF:
            continue
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
            union.update(_path_edges(dists[a][1], b))
    tree = _prune(g, _spanning(g, union), set(terms))
    return sum(g.edges[e]["cost"] for e in tree), tree


# ------------------------------------------------------------------ reading a tree ----------------------------------

def _tree_adj(g: Graph, eids: list[int]) -> dict[int, list[tuple[int, int]]]:
    adj: dict[int, list[tuple[int, int]]] = {}
    for e in eids:
        a, b = g.edges[e]["a"], g.edges[e]["b"]
        adj.setdefault(a, []).append((b, e))
        adj.setdefault(b, []).append((a, e))
    for lst in adj.values():
        lst.sort(key=lambda x: g.names[x[0]])
    return adj


def _first_down(g: Graph, adj, r: int) -> int | None:
    """Walking away from r, the first table reached by a one-to-many step (r's rows repeat there), or None."""
    seen, todo = {r}, [r]
    while todo:
        v = todo.pop(0)
        for w, e in adj.get(v, []):
            if w in seen:
                continue
            seen.add(w)
            if g.edges[e]["rel"].target != g.names[w]:      # walked from the one side to the many side
                return w
            todo.append(w)
    return None


def grain(g: Graph, eids: list[int], nodes: list[int]) -> int | None:
    adj = _tree_adj(g, eids)
    for r in nodes:
        if _first_down(g, adj, r) is None:
            return r
    return None


def _role_hits(g: Graph, eids: list[int], terms: set[int], words: list[str], roles: dict) -> int:
    if not words:
        return 0
    from .paths import _features, _role_score
    tables = [""] + [g.names[v] for v in sorted({x for e in eids for x in (g.edges[e]["a"], g.edges[e]["b"])} - terms)] + [""]
    return _role_score(words, _features(tables, [(g.edges[e]["rel"], True) for e in eids], roles))[0]


def _rank(g: Graph, eids: list[int], terms: set[int], words: list[str], roles: dict) -> tuple:
    from .paths import is_conditional
    nodes = sorted({x for e in eids for x in (g.edges[e]["a"], g.edges[e]["b"])} or terms)
    return (grain(g, eids, nodes) is None, -_role_hits(g, eids, terms, words, roles),
            sum(1 for e in eids if is_conditional(g.edges[e]["rel"])),
            sorted(_key(g.edges[e]["rel"]) for e in eids))


# ------------------------------------------------------------------ the answer -------------------------------------

def _resolve(plan: Plan, tables: list[str]) -> list[str]:
    names = {t.name.lower(): t.name for t in plan.schema}
    missing = [x for x in tables if str(x).lower() not in names]
    if missing:
        raise PlanInputError("tables: not in the schema: " + ", ".join(repr(m) for m in missing))
    return list(dict.fromkeys(names[str(x).lower()] for x in tables))


def _amount_columns(plan: Plan, table: str) -> list[str]:
    """Number columns that are neither key nor reference (by relationship or by a reference-like name), price or audit
    stamp: what a SUM over this table would add up."""
    from .amounts import is_price
    from .graphs import _AUDIT
    from .infer import _stem
    from .semantic_model import data_type
    refs = {c.lower() for r in list(plan.relationships) + list(getattr(plan, "extended", None) or []) if r.source == table
            for c in r.source_cols}
    key = {c.lower() for c in plan.keys.get(table, ([], ""))[0]}
    out = []
    for c in plan.schema[table].columns:
        n = c.name.lower()
        if n in key or n in refs or _stem(c.name)[1] or any(a in n for a in _AUDIT) or is_price(c.name, c.data_type):
            continue
        if data_type(c.data_type) in ("int64", "double", "decimal"):
            out.append(c.name)
    return out


def tree(plan: Plan, tables: list[str], validation: dict | None = None, role: str | None = None, top: int = 100,
         dialect: Dialect = TSQL, method: str = "auto") -> dict:
    """The smallest join tree connecting `tables` (two or more names); method "auto", "exact" or "approximate"."""
    from .graphs import _verified
    from .infer import _words
    from .paths import _pack_roles
    terminals = _resolve(plan, tables)
    if len(terminals) < 2:
        raise PlanInputError("tables: name at least two different tables")
    if len(terminals) > MAX_TERMINALS:
        raise PlanInputError(f"tables: {len(terminals)} tables in one tree is more than {MAX_TERMINALS}; split the question")
    verified = _verified(validation)
    roles = _pack_roles(plan)
    words = [w for w in _words(role or "") if w not in ("the", "a", "an", "of", "its", "id")]
    for conditional in (False, True):
        g = Graph(plan, verified, conditional, words, roles)
        terms = [g.index[t] for t in terminals]
        dists = {t: g.dijkstra({t: 0}) for t in terms}
        groups = _groups(g, terms, dists)
        if len(groups) == 1:
            break
    if len(groups) > 1:
        from .paths import missing_link_suggestions
        a, b = groups[0][0], groups[1][0]
        hint = missing_link_suggestions(plan, a, b, limit=1)
        raise PlanInputError(
            "tables: no chain of relationships connects " + " with ".join("{" + ", ".join(gr) + "}" for gr in groups)
            + f"; join_path(start={a!r}, end={b!r}) suggests the missing link"
            + (f" (for example {hint[0]['source']}.{hint[0]['source_cols'][0]} -> {hint[0]['target']})" if hint else "")
            + ", to be given in `confirmed`")
    tset = set(terms)
    approx_cost, approx_tree = kmb(g, terms, dists)
    within = {v for v in range(len(g.names)) if all(dists[t][0][v] <= approx_cost for t in terms)}
    k, n_within = len(terms), len(within)
    exact = method == "exact" or (method == "auto" and k <= EXACT_TERMINALS and n_within <= EXACT_TABLES)
    if exact:
        cost, eids = dreyfus_wagner(g, sorted(terms), within)
        found = [eids]
        for e in eids:                                       # other trees of the same cost lack one of these edges
            c2, t2 = dreyfus_wagner(g, sorted(terms), within, banned=e)
            if c2 == cost and sorted(t2) not in found:
                found.append(sorted(t2))
        found.sort(key=lambda t: _rank(g, t, tset, words, roles))
        eids = found[0]
        how = {"algorithm": "exact (Dreyfus-Wagner)",
               "why": (f"{k} tables asked, {n_within} tables can lie on a tree no dearer than the approximate one "
                       f"(cost {approx_cost / UNIT:g}): exact up to {EXACT_TERMINALS} tables asked over at most {EXACT_TABLES}")
               if method == "auto" else "exact, as asked"}
    else:
        cost, eids, found = approx_cost, approx_tree, [approx_tree]
        ratio = 2 * (1 - 1 / k)
        how = {"algorithm": "approximate (shortest-path metric closure, minimum spanning tree)",
               "why": (f"{k} tables asked over {n_within} tables in reach: more than the exact limit of {EXACT_TERMINALS} "
                       f"tables over {EXACT_TABLES}" if method == "auto" else "approximate, as asked"),
               "bound": (f"at most 2(1 - 1/l) times the cheapest tree, l its leaves (l <= {k}): the cheapest costs at least "
                         f"{cost / UNIT / ratio:.4g}"),
               "ties": "not looked for: equally cheap paths are taken in name order"}
    return _answer(plan, g, terminals, terms, eids, cost, found, how, conditional, words, role, roles, verified, top, dialect)


def _groups(g: Graph, terms: list[int], dists: dict) -> list[list[str]]:
    out: list[list[str]] = []
    left = list(terms)
    while left:
        t = left.pop(0)
        grp = [t] + [u for u in left if dists[t][0][u] < INF]
        left = [u for u in left if u not in grp]
        out.append([g.names[x] for x in grp])
    return out


def _answer(plan, g, terminals, terms, eids, cost, found, how, conditional, words, role, roles, verified, top, dialect):
    from .paths import _fan_out_why, _reads, _steps, fan_out
    tset = set(terms)
    nodes = sorted({x for e in eids for x in (g.edges[e]["a"], g.edges[e]["b"])} or tset, key=lambda v: g.names[v])
    adj = _tree_adj(g, eids)
    r = grain(g, eids, nodes)
    root = r if r is not None else terms[0]
    # the join order: breadth first from the grain (or the first table asked), neighbours by name
    order, seen, todo = [], {root}, [root]
    while todo:
        v = todo.pop(0)
        for w, e in adj.get(v, []):
            if w not in seen:
                seen.add(w)
                order.append((v, w, e))
                todo.append(w)
    edges = []
    for v, w, e in order:
        rel = g.edges[e]["rel"]
        st = _steps(plan, g.names[v], [(rel, rel.source == g.names[v])], verified, roles)[0]
        if e in g.parallel:
            st["also"] = [f"{x.source}.{'+'.join(x.source_cols)} -> {x.target}" for x in g.parallel[e]]
        edges.append(st)
    out: dict = {"tables": terminals,
                 "tree": {**how, "cost": round(cost / UNIT, 4), "links": len(eids),
                          "through": [g.names[v] for v in nodes if v not in tset]},
                 "edges": edges, "reads": _reads({"steps": edges}) if edges else ""}
    if conditional:
        out["tree"]["conditional"] = ("the tables are not connected over key joins alone, so the plan's conditional links "
                                      f"were walked too (cost plus {CONDITIONAL_EXTRA:g} each); a step's `conditional` "
                                      "says for which rows")
    if len(found) > 1:
        out["ties"] = {"line": (f"{len(found)} trees of cost {cost / UNIT:g} connect these tables (found by leaving out each "
                                "link of the first in turn). This one comes first by: no repeated rows, then the words of role"
                                + (f" ({role!r})" if words else "") + ", then fewer conditional links, then the links' names; "
                                "pick another if your question means it" + ("" if words else ", or call again with role=")),
                       "others": [_reads({"steps": _plain_steps(plan, g, t, verified, roles)}) for t in found[1:]]}
    elif "ties" not in how and how["algorithm"].startswith("exact"):
        out["tree"]["ties"] = "none: no other tree of the same cost"
    parallel = [st for st in edges if st.get("also")]
    if parallel:
        out["choose"] = ("equally cheap links join the same two tables ("
                         + "; ".join(f"{st['from']} - {st['to']}: also {', '.join(st['also'])}" for st in parallel)
                         + "); the first by " + ("role, then " if words else "") + "name is used. "
                         + "Pick the one your question means"
                         + ("" if words else ", or call again with role= naming it (\"ship to\", \"payer\")"))
    if r is not None:
        out["grain"] = {"table": g.names[r],
                        "why": (f"every other table is reached from {g.names[r]} by many-to-one steps, so the join has at most "
                                f"one row per {g.names[r]} row and repeats none of them (inner joins drop rows whose reference "
                                "finds no row)")}
    else:
        pivots = sorted((v for v in nodes if sum(1 for _, e in adj.get(v, []) if g.edges[e]["rel"].target == g.names[v]) >= 2),
                        key=lambda v: g.names[v])
        fo = []
        for p in pivots:
            sides = [g.names[w] for w, e in adj[p] if g.edges[e]["rel"].target == g.names[p]]
            fo.append({"at": g.names[p], "branches": sides,
                       "why": (f"{g.names[p]} is the one side of the links from {', '.join(sides)}: each row on one side is "
                               f"joined to every row on the other side that shares its {g.names[p]} row, so totals over "
                               "either side repeat"),
                       "instead": (f"sum each side to the key of {g.names[p]} first (one GROUP BY per side) and join the sums, "
                                   "or ask for each side's tables apart")})
        out["fan_out"] = fo
    pairs = list(combinations(terminals, 2)) if len(terminals) <= PAIRS_UP_TO else [(terminals[0], t) for t in terminals[1:]]
    checks = []
    for a, b in pairs:
        chain_tables, chain = _tree_path(g, adj, g.index[a], g.index[b])
        steps = _steps(plan, a, chain, verified, roles)
        item = {"between": [a, b], "tables": chain_tables}
        pivot = fan_out(chain_tables, steps)
        if pivot:
            item["fan_out"] = _fan_out_why(a, b, pivot)
        checks.append(item)
    out["paths"] = checks
    amounts = []
    for v in nodes:
        cols = _amount_columns(plan, g.names[v])
        if not cols:
            continue
        down = _first_down(g, adj, v)
        amounts.append({"table": g.names[v], "columns": cols, "repeated": down is not None,
                        "why": (f"its rows repeat once per matching {g.names[down]} row: a SUM over it in this join counts "
                                "some rows more than once" if down is not None else "no row of it repeats in this join")})
    if amounts:
        out["amounts"] = amounts
    out["sql"] = _sql(plan, g, root, order, terminals, top, dialect)
    return out


def _plain_steps(plan, g, eids, verified, roles) -> list[dict]:
    """The links of a tree as steps, each from its many side, in name order (for listing an equally cheap tree)."""
    from .paths import _steps
    rels = sorted((g.edges[e]["rel"] for e in eids), key=_key)
    return [_steps(plan, r.source, [(r, True)], verified, roles)[0] for r in rels]


def _tree_path(g: Graph, adj, a: int, b: int) -> tuple[list[str], list[tuple[Relationship, bool]]]:
    back = {a: None}
    todo = [a]
    while todo:
        v = todo.pop(0)
        for w, e in adj.get(v, []):
            if w not in back:
                back[w] = (v, e)
                todo.append(w)
    chain, v = [], b
    while back[v] is not None:
        u, e = back[v]
        rel = g.edges[e]["rel"]
        chain.append((rel, rel.source == g.names[u]))
        v = u
    chain.reverse()
    tables = [g.names[a]]
    for rel, fwd in chain:
        tables.append(rel.target if fwd else rel.source)
    return tables, chain


def _sql(plan: Plan, g: Graph, root: int, order, terminals: list[str], top: int, dialect: Dialect) -> str:
    """SELECT … FROM the grain (or the first table asked) JOIN … in breadth-first order, so every ON refers to a table
    joined before it; the key of each table asked, named table_column."""
    from .paths import _extra_on
    from .prefixed_names import in_schema
    schema = plan.schema.schema
    qi = dialect.quote
    alias = {root: "t0"}
    joins = []
    for v, w, e in order:
        alias[w] = f"t{len(alias)}"
        rel = g.edges[e]["rel"]
        src, tgt = (v, w) if rel.source == g.names[v] else (w, v)
        on = [f"{alias[src]}.{qi(a)} = {alias[tgt]}.{qi(b)}" for a, b in zip(rel.source_cols, rel.target_cols)]
        on += _extra_on(rel, alias[src], alias[tgt], qi)
        joins.append(f"JOIN {dialect.table(schema, g.names[w])} AS {alias[w]} ON {' AND '.join(on)}")
    select = []
    for t in terminals:
        key = plan.keys.get(t, ([plan.schema[t].column_names[0]], ""))[0] or [plan.schema[t].column_names[0]]
        select += [f"{alias[g.index[t]]}.{qi(c)} AS {qi(f'{t}_{in_schema(plan.schema, t, c)}')}" for c in key]
    return dialect.select(", ".join(select), f"\nFROM {dialect.table(schema, g.names[root])} AS t0\n" + "\n".join(joins), top)


def answer(plan: Plan, start: str, end: str, tables: list[str] | None = None, role: str | None = None,
           dialect: Dialect = TSQL, compact: bool = True, validation: dict | None = None) -> dict:
    """join_path's answer: with the switch off, or with no table beyond start and end, exactly paths.join_path's;
    otherwise the tree over start, end and `tables`."""
    from . import paths
    if not tables or not on():
        return paths.join_path(plan, start, end, validation=validation, dialect=dialect, role=role, compact=compact)
    asked = _resolve(plan, [start, end] + list(tables))
    if len(asked) <= 2:
        return paths.join_path(plan, start, end, validation=validation, dialect=dialect, role=role, compact=compact)
    return tree(plan, asked, validation=validation, role=role, dialect=dialect)
