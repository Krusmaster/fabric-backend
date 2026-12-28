"""Graph theory on the plan: tables are nodes, relationships are directed edges (many side -> one side) with a
certainty per rule. Pure Python, deterministic (sorted node order, fixed tie-breaks), no data queries except the
inclusion check that `suggest_relationships` asks evidence.py to run.

Edge certainty (weight) and cost = 1 / certainty:

| Origin of the relationship                                   | certainty | cost  |
| ------------------------------------------------------------ | --------- | ----- |
| R0 declared foreign key, `confirmed` by the caller           | 1.0       | 1.00  |
| any rule, and `evidence.validate` said the link holds        | 0.9       | 1.11  |
| R1 column named after the target table                       | 0.8       | 1.25  |
| R2 column with the target key's name                         | 0.6       | 1.67  |
| R3 all columns of a composite key present                    | 0.5       | 2.00  |
| R4 role prefix or abbreviation (weaker name match)           | 0.5       | 2.00  |

A verified link (holds, no orphans) is worth 0.9 whatever its rule, but a declared or confirmed one keeps 1.0.
"""
from __future__ import annotations

import math
import re
from collections import deque

from .infer import Plan, Relationship, _abbreviates, _bases, _norm, _stem, _singulars, _tn_forms, _words

WEIGHTS = {"R0": 1.0, "confirmed": 1.0, "verified": 0.9, "R1": 0.8, "R2": 0.6, "R3": 0.5, "R4": 0.5}
CROSS_WEIGHTS = {"X3": 0.9,            # MLD: an accepted link between schemas (MULTI-SOURCE.md); apart, so `weights` reads as before
                 "X4": 0.7}            # MLE: accepted by a weaker name (R3/R4/R5 shapes), counted: below X3, above R4 inside a schema
DEFAULT_WEIGHT = 0.5
PAGERANK_DAMPING = 0.85
PAGERANK_ROUNDS = 100
MEASURE_TYPES = ("int64", "double", "decimal", "dateTime")


# ------------------------------------------------------------------ edges and weights -----------

def _verified(validation: dict | None) -> set[tuple]:
    out = set()
    for r in (validation or {}).get("relationships", []):
        if str(r.get("verdict", "")).startswith("holds"):
            out.add((r["source"], tuple(c.lower() for c in r["columns"]), r["target"]))
    return out


def certainty(r: Relationship, verified: set[tuple] = frozenset()) -> float:
    base = WEIGHTS.get(r.rule, CROSS_WEIGHTS.get(r.rule, DEFAULT_WEIGHT))
    if base < WEIGHTS["verified"] and r.key in verified:
        return WEIGHTS["verified"]
    return base


def edges(plan: Plan, validation: dict | None = None) -> list[dict]:
    """One dict per relationship: source, target, columns, rule, certainty, cost — sorted for determinism."""
    ok = _verified(validation)
    out = []
    for r in plan.relationships:
        w = certainty(r, ok)
        out.append({"source": r.source, "target": r.target, "columns": list(r.source_cols), "target_columns": list(r.target_cols),
                    "rule": r.rule, "certainty": w, "cost": round(1 / w, 4), "verified": r.key in ok, "rel": r})
    out.sort(key=lambda e: (e["source"], e["target"], e["columns"]))
    return out


def _adjacency(plan: Plan, es: list[dict]) -> tuple[dict[str, list[dict]], dict[str, list[dict]], dict[str, list[tuple[str, dict]]]]:
    """out-edges, in-edges, and the undirected view (neighbour, edge)."""
    out: dict[str, list[dict]] = {t.name: [] for t in plan.schema}
    inn: dict[str, list[dict]] = {t.name: [] for t in plan.schema}
    und: dict[str, list[tuple[str, dict]]] = {t.name: [] for t in plan.schema}
    for e in es:
        if e["source"] in out and e["target"] in inn:
            out[e["source"]].append(e)
            inn[e["target"]].append(e)
            und[e["source"]].append((e["target"], e))
            und[e["target"]].append((e["source"], e))
    return out, inn, und


# ------------------------------------------------------------------ centrality -------------------

def betweenness(nodes: list[str], und: dict[str, list[tuple[str, dict]]]) -> dict[str, float]:
    """Brandes' algorithm on the undirected, unweighted graph (how often a table sits on the shortest route between
    two others); normalised to [0, 1] by (n-1)(n-2)/2."""
    bc = {v: 0.0 for v in nodes}
    near = {v: sorted(w for w, _ in und[v]) for v in nodes}   # HARDEN1: sorted once, and only what `s` reaches is held
    for s in nodes:
        if not near[s]:
            continue                                          # a table without a link is on no route
        stack: list[str] = []
        pred: dict[str, list[str]] = {s: []}
        sigma, dist = {s: 1.0}, {s: 0}
        q = deque([s])
        while q:
            v = q.popleft()
            stack.append(v)
            for w in near[v]:
                if w not in dist:
                    dist[w], sigma[w], pred[w] = dist[v] + 1, 0.0, []
                    q.append(w)
                if dist[w] == dist[v] + 1:
                    sigma[w] += sigma[v]
                    pred[w].append(v)
        delta = {v: 0.0 for v in stack}
        while stack:
            w = stack.pop()
            for v in pred[w]:
                delta[v] += sigma[v] / sigma[w] * (1 + delta[w])
            if w != s:
                bc[w] += delta[w]
    n = len(nodes)
    scale = (n - 1) * (n - 2) if n > 2 else 1          # undirected: each pair counted twice above, so no extra /2
    return {v: round(bc[v] / scale, 4) for v in nodes}


def pagerank(nodes: list[str], out: dict[str, list[dict]], damping: float = PAGERANK_DAMPING, rounds: int = PAGERANK_ROUNDS) -> dict[str, float]:
    """Power iteration on the directed graph (a reference is a vote for its target), uniform start, dangling mass
    spread evenly; fixed round count, so the same plan gives the same numbers."""
    n = len(nodes)
    if n == 0:
        return {}
    rank = {v: 1.0 / n for v in nodes}
    for _ in range(rounds):
        dangling = sum(rank[v] for v in nodes if not out[v])
        new = {v: (1 - damping) / n + damping * dangling / n for v in nodes}
        for v in nodes:
            if out[v]:
                share = rank[v] / len(out[v])
                for e in out[v]:
                    new[e["target"]] += damping * share
        rank = new
    return {v: round(rank[v], 4) for v in nodes}


# ------------------------------------------------------------------ roles ------------------------

_AUDIT = ("modified", "created", "updated", "rowguid", "last_update", "lastupdate", "inserted", "loaded", "etl")


def measure_share(plan: Plan, table: str, ref_cols: set[str]) -> float:
    """Among the columns that are neither key nor reference nor audit stamps, the share that are numbers or dates. A price
    per unit (list_price, NETPR; amounts.is_price) is an attribute of the row it describes, not a measure: a products
    table with a list price stays a dimension."""
    from .amounts import is_price
    from .semantic_model import data_type
    t = plan.schema[table]
    key = {c.lower() for c in plan.keys.get(table, ([], ""))[0]}
    rest = [c for c in t.columns if c.name.lower() not in key and c.name.lower() not in ref_cols
            and not any(a in c.name.lower() for a in _AUDIT)]
    if not rest:
        return 0.0
    return round(sum(1 for c in rest if data_type(c.data_type) in MEASURE_TYPES and not is_price(c.name, c.data_type)) / len(rest), 2)


def roles(plan: Plan, es: list[dict], bc: dict[str, float]) -> dict[str, dict]:
    """fact / dimension / bridge / isolated / other, each with the numbers that decided it."""
    out, inn, _ = _adjacency(plan, es)
    refs = {t.name: {c.lower() for e in out[t.name] for c in e["columns"]} for t in plan.schema}
    share = {t.name: measure_share(plan, t.name, refs[t.name]) for t in plan.schema}
    max_bc = max(bc.values(), default=0.0)
    result: dict[str, dict] = {}
    for t in plan.schema:
        n, o, i = t.name, len(out[t.name]), len(inn[t.name])
        key_rule = plan.keys.get(n, ([], "K3"))[1]
        why = f"out {o}, in {i}, betweenness {bc[n]}, measure share {share[n]}"
        if o == 0 and i == 0:
            result[n] = {"role": "isolated", "why": "no relationships in or out"}
        elif key_rule == "K4" or (o >= 2 and i == 0 and len(plan.schema[n].columns) - len(refs[n]) <= 1):
            result[n] = {"role": "bridge", "why": f"many-to-many pattern: {o} references out and {'a junction key (K4)' if key_rule == 'K4' else 'no columns of its own'}; {why}"}
        elif i == 0 and o >= 1 and (o >= 2 or share[n] >= 0.5):
            result[n] = {"role": "fact", "why": f"nothing points at it, {o} reference(s) out, measures {share[n]}; {why}"}
        elif i >= 1 and o <= 1 and share[n] < 0.3:
            result[n] = {"role": "dimension", "why": f"{i} reference(s) in, {o} out, few measures ({share[n]}); {why}"}
        else:
            result[n] = {"role": "other", "why": why}
    # a header table: pointed at by a fact, pointing at dimensions, with measures of its own (orders between order_items and customers)
    changed = True
    while changed:
        changed = False
        for n, r in result.items():
            if r["role"] == "other":
                from_fact = any(result[e["source"]]["role"] == "fact" for e in inn[n])
                if from_fact and out[n] and share[n] >= 0.3:
                    result[n] = {"role": "fact", "why": f"pointed at by a fact table, {len(out[n])} reference(s) out, measures {share[n]} (a header table); " + r["why"]}
                    changed = True
    for n, r in result.items():
        if r["role"] == "other":
            o, i = len(out[n]), len(inn[n])
            if i >= 1 and o >= 2 and bc[n] >= 0.5 * max_bc and max_bc > 0:
                result[n] = {"role": "bridge", "why": f"high betweenness ({bc[n]} of max {max_bc}) as a many side between {o} tables with {i} in; " + r["why"]}
            elif i >= 1 and o <= 1:
                result[n] = {"role": "dimension", "why": f"{i} reference(s) in, {o} out; " + r["why"]}
            elif i == 0 and o >= 1:
                result[n] = {"role": "dimension", "why": f"a leaf that only refers to others (a child entity without measures); " + r["why"]}
    from .source_cards3 import pack_roles                # SYS5: what the pack says a table is; only with its switch
    return pack_roles(plan, result, share)


# ------------------------------------------------------------------ communities ------------------

def communities(nodes: list[str], und: dict[str, list[tuple[str, dict]]], pr: dict[str, float]) -> list[dict]:
    """Label propagation on the undirected graph with certainty as edge weight, nodes visited in sorted order, ties
    broken by the smallest label, at most 50 rounds: deterministic. Each area is named after its highest-PageRank
    table."""
    label = {v: v for v in nodes}
    for _ in range(50):
        changed = False
        for v in nodes:
            if not und[v]:
                continue
            score: dict[str, float] = {}
            for w, e in und[v]:
                score[label[w]] = score.get(label[w], 0.0) + e["certainty"]
            best = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            if best != label[v]:
                label[v] = best
                changed = True
        if not changed:
            break
    groups: dict[str, list[str]] = {}
    for v in nodes:
        groups.setdefault(label[v], []).append(v)
    out = []
    for members in groups.values():
        central = sorted(members, key=lambda m: (-pr.get(m, 0), m))[0]
        out.append({"name": f"{central} area", "central_table": central, "tables": sorted(members)})
    out.sort(key=lambda g: (-len(g["tables"]), g["name"]))
    return out


# ------------------------------------------------------------------ spanning forest and cycles ---

def spanning_forest(plan: Plan, es: list[dict]) -> tuple[list[dict], list[dict]]:
    """Kruskal on certainty (highest first; ties: fewer references leaving the source go later, so a fact table keeps
    its direct links; then names): the relationships a semantic model can have active at once. The rest are inactive
    with the reason."""
    out_deg: dict[str, int] = {}
    for e in es:
        out_deg[e["source"]] = out_deg.get(e["source"], 0) + 1
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    active, inactive = [], []
    for e in sorted(es, key=lambda e: (-e["certainty"], -out_deg[e["source"]], e["source"], e["target"], e["columns"])):
        a, b = find(e["source"]), find(e["target"])
        if a == b:
            if any(x["source"] == e["source"] and x["target"] == e["target"] for x in active):
                why = "a relationship between these two tables is already active"
            else:
                path = _forest_path(active, e["source"], e["target"])
                why = ("it would close a cycle with " + " - ".join(path) + "; the active path has certainty "
                       f"{min((x['certainty'] for x in active if x['source'] in path and x['target'] in path), default=e['certainty'])}, this link {e['certainty']}")
            inactive.append({**e, "why": why})
            continue
        parent[a] = b
        active.append(e)
    return active, inactive


# ------------------------------------------------------------------ BL51: the counted evidence decides ---------------
# Backlog C-33 (FINDINGS-13NOV B7, ADDENDUM XA2 and XB1). On the SAP-shaped sample the forest above, which ranks by the
# rule's certainty alone, left VBAP -> VBAK and VBAK -> KNA1 inactive and kept ZSD_ORDER_EXT -> LIKP active, a guess
# by R3 that validate_plan counts as 301 of 301 rows pointing at nothing. When validate_plan's answer has counted at
# least one of the links, the active set is chosen by the counts instead, by these rules, in this order:
#
#   1. A link counted with no match at all (every row with a value points at nothing) is never active. That holds for a
#      declared or confirmed link too (BL63, the founder's decision on BL51's first question): it stays inactive and carries
#      a warning (`confirmed_without_match`) in the model's summary, its README and validate_plan's answer, so a
#      person looks at the columns or the confirmation again. There is no threshold: one matching row is "counted with
#      matches" (BL63, the second question); the share only breaks ties (3d).
#   2. Columns that point at more than one table (the same source columns, several targets) are ambiguous. Links of
#      such a group that the count refuted (rule 1) drop out; when exactly one is left that was counted with matches,
#      it is the one; when two or more were counted with matches, none of them is active and a person chooses
#      (`confirmed`), never guessed; a declared or confirmed link of the group is the one whatever the counts.
#   3. The rest are ranked, and Kruskal keeps one active path between any two tables (a tabular model allows no more):
#      a. evidence: declared or confirmed, then counted with matches (holds, or some rows point at nothing), then not
#         counted (no rows to check, or not counted in this answer);
#      b. origin: declared/confirmed, then a knowledge pack or published metadata (SAP pack, CSN), then R1, R2, then
#         R3/R4 and the rest: a pack's link ranks above a guess by name;
#      c. shape: a link whose columns are all part of its own table's key (an item to its header, VBAP -> VBAK), then a
#         link to a dimension (a header to its master data, VBAK -> KNA1), then the rest (one document to another);
#      d. the share of rows with a value that match (holds is 1);
#      e. the forest's own tie-breaks (references leaving the source, then names).
#
# Without counts nothing here runs, and the forest above decides exactly as before. Counts only, never a row value.

COUNTED_RULE = ("The active set follows validate_plan's counts (BL51) and keeps one path between any two tables: a link counted "
                "with no match is never active, even when it is declared or confirmed (then it carries a warning); columns "
                "that point at several tables are ambiguous, and when the counts do not choose one a person does (`confirmed`); "
                "then declared or confirmed links rank first, then links counted with matches (one matching row is enough; "
                "there is no threshold), then links not counted; within that a pack's link ranks above a guess by name (R1, "
                "R2, then R3/R4), an item's link to its header and a link to a dimension above a link between two other tables, "
                "and more matching rows above fewer.")

COUNTED_ORIGIN = {"R0": 4, "confirmed": 4, "decided": 4, "SAP pack": 3, "CSN metadata": 3, "R1": 2, "R2": 1}
DECLARED = ("R0", "confirmed", "decided")
SHAPES = {2: "an item to its header (the link's columns are part of its own key)", 1: "a link to a dimension",
          0: "one table to another that is not a dimension",
          3: "a line to its document, as the pack says",      # SYS5: 3 and -1 only by the packs of KRUSGRAPH_SOURCE_CARDS3
          -1: "a table that only ties two documents together, as the pack says"}


class FilterPaths:
    """Power BI's rule for active relationships, as filters travel: a relationship (many side -> one side, single
    cross-filter direction, as the draft writes them) lets a filter on the one side reach the many side. A model is
    ambiguous when a filter on one table can reach another by two routes. Two facts sharing two dimensions (orders and
    invoices both on customer and material) are not: no table filters another two ways, and both stay active, where
    the undirected forest would cut one. `clash(source, target)` says in words which two routes an extra relationship
    would open, or "" when it opens none; `add` records it as active."""

    def __init__(self) -> None:
        self.down: dict[str, list[str]] = {}            # one side -> many sides it filters
        self.up: dict[str, list[str]] = {}

    def _reach(self, start: str, step: dict[str, list[str]]) -> dict[str, list[str]]:
        """table -> the route from start to it (start itself included), breadth first in name order."""
        routes = {start: [start]}
        q = deque([start])
        while q:
            v = q.popleft()
            for w in sorted(step.get(v, [])):
                if w not in routes:
                    routes[w] = routes[v] + [w]
                    q.append(w)
        return routes

    def clash(self, source: str, target: str) -> str:
        if source == target:
            return f"{source} would filter itself"
        above = self._reach(target, self.up)            # tables whose filter reaches the one side (target), routes reversed
        below = self._reach(source, self.down)          # tables the many side (source) filters
        for x in sorted(above):
            if x in below:
                return (f"a filter on {source} already reaches {x} ({' -> '.join(below[x])}), and {x} reaches {target}, so this "
                        "link would make a loop of filters")
            reached = self._reach(x, self.down)
            for y in sorted(below):
                if y in reached:
                    new = list(reversed(above[x])) + below[y]
                    return (f"a filter on {x} would reach {y} two ways: {' -> '.join(reached[y])} (active) and "
                            f"{' -> '.join(new)} (through this link)")
        return ""

    def add(self, source: str, target: str) -> None:
        self.down.setdefault(target, []).append(source)
        self.up.setdefault(source, []).append(target)


DECLARED_WORDS = {"R0": "declared by the source", "confirmed": "confirmed (`confirmed`)", "decided": "decided (`decide`)"}


def no_match_warning(source: str, columns: list[str], target: str, rule: str, rows: int, orphans: int) -> str:
    """BL63: the words for a declared or confirmed link the counts found no match for (counts only, never a value)."""
    return (f"{source}.{'+'.join(columns)} -> {target} is {DECLARED_WORDS.get(rule, rule)}, but validate_plan counted no match: "
            f"{orphans} of {rows} rows with a value point at nothing in {target}. It is not made active; check the columns "
            "and the confirmation (a wrong column, a different code format, or a target that holds other documents)")


def confirmed_without_match(plan: Plan, validation: dict | None) -> list[dict]:
    """BL63: the declared or confirmed links (R0, `confirmed`, `decided`) validate_plan counted with no match at all,
    each with its counts and a warning in words; [] when there are none or nothing was counted. Counts only."""
    if not validation or not validation.get("relationships"):
        return []
    out = []
    counts_of = link_counts(plan, validation)
    for r in plan.relationships:
        c = counts_of.get(r.key)
        if r.rule in DECLARED and c and c["state"] == "fails" and c["rows_with_value"] and c["matched"] == 0:
            out.append({"source": r.source, "columns": list(r.source_cols), "target": r.target, "rule": r.rule,
                        "rows_with_value": c["rows_with_value"], "orphans": c["orphans"], "active": False,
                        "warning": no_match_warning(r.source, r.source_cols, r.target, r.rule, c["rows_with_value"], c["orphans"])})
    return out


R3_TARGETS_RULE = ("R3 links a table to every table whose composite key it holds, so the same columns can point at several "
                   "tables (XB1). validate_plan counts every one of them in the same answer, and the counts decide (BL51 rule 2): "
                   "the links counted with no match are refuted; when exactly one is left with matches, it is the one; when two "
                   "or more have matches, none is guessed and a person chooses with `confirmed`; a declared or confirmed link of "
                   "the group is the one. The plan itself is unchanged: plan_backend still lists every target, and the semantic "
                   "model with counts makes only the chosen one active.")


def r3_targets(plan: Plan, validation: dict | None, tables: set[str] | None = None) -> list[dict]:
    """E5 (XB1, the founder's option (b)): for every group of the same source columns pointing at several tables, at least one
    by R3, what validate_plan's counts decide, by BL51's rule 2 (the same rule counted_forest applies to the model):
    {"source", "columns", "decision", "chosen" (a table or None), "candidates" (a person chooses among them, for
    `person_chooses`), "targets": [{"target", "rule", "state", "rows_with_value", "orphans", "matched", "said"}], "why"}.
    decision: "counts_pick" (exactly one counted with matches), "declared" (a declared or confirmed link of the group),
    "person_chooses" (two or more counted with matches), "refuted" (every one counted with no match) or "not_decided"
    (none with matches, and some not counted or with no rows to check). [] without counts or without such a group, so
    an answer without one is as before. `tables`: only groups whose source and targets are all among them. Counts only,
    never a row value."""
    if not validation or not validation.get("relationships"):
        return []
    groups: dict[tuple, list[Relationship]] = {}
    for r in plan.relationships:
        groups.setdefault((r.source, tuple(c.lower() for c in r.source_cols)), []).append(r)
    counts_of = None
    out = []
    for (source, _cols), members in groups.items():
        if len({m.target for m in members}) < 2 or not any(m.rule == "R3" for m in members):
            continue
        if tables is not None and not ({source} | {m.target for m in members}) <= tables:
            continue
        counts_of = counts_of if counts_of is not None else link_counts(plan, validation)
        counted = [(m, counts_of.get(m.key)) for m in members]
        if not any(c and c["state"] != "not_counted" for _m, c in counted):
            continue                                       # none of the group counted in this answer: nothing to say

        def matched(c: dict | None) -> bool:
            if not c or c["state"] not in ("holds", "fails"):
                return False
            return c["state"] == "holds" if c["matched"] is None else c["matched"] > 0

        def no_match(c: dict | None) -> bool:
            return bool(c) and c["state"] == "fails" and bool(c["rows_with_value"]) and c["matched"] == 0

        alive = [(m, c) for m, c in counted if not no_match(c)]
        declared = [(m, c) for m, c in alive if m.rule in DECLARED]
        winners = declared or [(m, c) for m, c in alive if matched(c)]
        what = (f"{source}.{'+'.join(members[0].source_cols)} points at {len({m.target for m in members})} tables "
                f"({', '.join(sorted({m.target for m in members}))})")
        refuted = [m.target for m, c in counted if no_match(c)]
        gone = f"; refuted, counted with no match: {', '.join(refuted)}" if refuted else ""
        chosen, candidates = None, []
        if len(winners) == 1:
            w, c = winners[0]
            chosen = w.target
            decision = "declared" if declared else "counts_pick"
            why = (f"{what}; the link to {w.target} is the one ({DECLARED_WORDS[w.rule] if declared else _count_said(c)})"
                   f"{gone}; the semantic model with these counts makes only it active (BL51 rule 2)")
        elif len(winners) > 1:
            candidates = [m.target for m, _c in winners]
            decision = "person_chooses"
            why = (f"{what}, and the counts do not choose: "
                   + "; ".join(f"{m.target}: {_count_said(c)}" for m, c in winners)
                   + f"{gone}. Nothing is guessed and none is active: a person chooses one with `confirmed` (BL51 rule 2)")
        elif len(refuted) == len(counted):
            decision = "refuted"
            why = (f"{what}, and every one is counted with no match{gone.replace('; refuted, counted with no match', ':')}; "
                   "the R3 link is refuted and none is active (BL51 rule 1)")
        else:
            decision = "not_decided"
            why = (f"{what}; none is counted with matches"
                   + "".join(f"; {m.target}: {_count_said(c)}" for m, c in counted)
                   + ". Counting the rest (validate_plan with the same tables) or `confirmed` decides")
        out.append({"source": source, "columns": list(members[0].source_cols), "decision": decision, "chosen": chosen,
                    **({"candidates": candidates} if candidates else {}),
                    "targets": [{"target": m.target, "rule": m.rule, "state": (c or {}).get("state", "not_counted"),
                                 "rows_with_value": (c or {}).get("rows_with_value"), "orphans": (c or {}).get("orphans"),
                                 "matched": (c or {}).get("matched"), "said": _count_said(c)} for m, c in counted],
                    "why": why})
    return out


def link_counts(plan: Plan, validation: dict | None) -> dict[tuple, dict]:
    """Relationship key -> the count of it in validate_plan's answer: {"state", "reason", "rows_with_value", "orphans",
    "matched"}. The state is counts.summary's (BL33: one count everywhere); the numbers are validate_plan's own."""
    if not validation:
        return {}
    from . import counts
    summary = counts.summary(plan, validation)
    entries: dict[tuple, dict] = {}
    for r in validation.get("relationships") or []:
        if not r.get("kind"):
            entries.setdefault((r["source"], tuple(str(c).lower() for c in r["columns"]), r["target"]), r)
    out = {}
    for it in summary["items"]:
        if it["kind"] != "link":
            continue
        key = (it["source"], tuple(str(c).lower() for c in it["columns"]), it["target"])
        e = entries.get(key) or {}
        if e and "rows_with_value" not in e:             # a verdict without its numbers (an older or hand-made answer):
            ok = str(e.get("verdict", "")).startswith("holds")      # the verdict alone, as edges() reads it
            out[key] = {"state": "holds" if ok else "fails", "reason": str(e.get("verdict", "")), "rows_with_value": None,
                        "orphans": None, "matched": None}
            continue
        rows, orphans = int(e.get("rows_with_value") or 0), int(e.get("orphans") or 0)
        out[key] = {"state": it["state"], "reason": it["reason"], "rows_with_value": rows, "orphans": orphans,
                    "matched": max(rows - orphans, 0)}
    return out


def _count_said(c: dict | None) -> str:
    if not c or c["state"] == "not_counted":
        return "not counted"
    if c["state"] == "no_rows":
        return "counted, no rows with a value to check"
    if c["rows_with_value"] is None:
        return f"counted: {c['reason']}"
    return (f"counted, {c['matched']} of {c['rows_with_value']} rows with a value match"
            + ("" if c["state"] == "holds" else f" ({c['state']}: {c['reason']})"))


def counted_forest(plan: Plan, es: list[dict], counted: dict[int, dict], basis: dict[int, Relationship] | None = None,
                   role_of: dict[str, str] | None = None, keys: dict | None = None) -> tuple[list[dict], list[dict]]:
    """The active set by the counted rules above. `counted`: id(edge's rel) -> link_counts entry (absent: not counted);
    `basis`: id(edge's rel) -> the relationship of the plan as validated (the source plan, when the edges are the
    silver layer's carried ones), for the shape; `role_of`: table -> role (graphs.roles); `keys`: that plan's keys (a
    carried plan's key is one combined column, so the shape is read on the source plan's key). Returns (active,
    inactive) edge copies, each with "why" (in words, with the count) and "counted" (the count, or None)."""
    basis = basis or {}
    role_of = role_of or {}
    keys = plan.keys if keys is None else keys

    def count(e: dict) -> dict | None:
        return counted.get(id(e["rel"]))

    def matched(e: dict) -> bool:
        c = count(e)
        if not c or c["state"] not in ("holds", "fails"):
            return False
        return c["state"] == "holds" if c["matched"] is None else c["matched"] > 0

    def no_match(e: dict) -> bool:
        c = count(e)
        return bool(c) and c["state"] == "fails" and bool(c["rows_with_value"]) and c["matched"] == 0

    def declared(e: dict) -> bool:
        return e["rule"] in DECLARED

    from .source_cards3 import link_shapes
    by_pack = link_shapes(plan)                         # SYS5: empty with its switch off

    def shape(e: dict) -> int:
        r = basis.get(id(e["rel"]), e["rel"])
        own = {c.lower() for c in keys.get(r.source, ([], ""))[0]}
        if id(r) in by_pack:
            return by_pack[id(r)]
        if own and all(c.lower() in own for c in r.source_cols):
            return 2
        return 1 if role_of.get(r.target) == "dimension" else 0

    def evidence(e: dict) -> int:
        return 2 if declared(e) else 1 if matched(e) else 0

    def said(e: dict) -> str:
        return (f"{_count_said(count(e))}; {plan.label(e['rule'], e['source'])}; {SHAPES[shape(e)]}")

    inactive: list[dict] = []
    left: list[dict] = []
    for e in es:
        if no_match(e):
            c = count(e)
            why = (f"counted with no match: {c['orphans']} of {c['rows_with_value']} rows with a value "
                   f"point at nothing in {e['target']}, so it is never active (BL51 rule 1)")
            if declared(e):                              # BL63: not even when declared or confirmed, and said loudly
                r = basis.get(id(e["rel"]), e["rel"])
                warning = no_match_warning(r.source, r.source_cols, r.target, e["rule"], c["rows_with_value"], c["orphans"])
                inactive.append({**e, "counted": c, "warning": warning, "why": f"{why}; warning: {warning}"})
                continue
            inactive.append({**e, "counted": c, "why": why})
        else:
            left.append(e)
    groups: dict[tuple, list[dict]] = {}
    for e in es:
        groups.setdefault((e["source"], tuple(c.lower() for c in e["columns"])), []).append(e)
    out_of_group: set[int] = set()
    kept = {id(e) for e in left}
    for (source, cols), members in sorted(groups.items()):
        if len({m["target"] for m in members}) < 2:
            continue
        alive = [m for m in members if id(m) in kept]
        what = f"{source}.{'+'.join(members[0]['columns'])} points at {len({m['target'] for m in members})} tables ({', '.join(sorted({m['target'] for m in members}))})"
        winners = [m for m in alive if declared(m)] or [m for m in alive if matched(m)]
        if len(winners) == 1:
            w = winners[0]
            for m in alive:
                if m is not w:
                    out_of_group.add(id(m))
                    inactive.append({**m, "counted": count(m), "why": (f"ambiguous: {what}; the link to {w['target']} is the one "
                                                                        f"({_count_said(count(w))}), this link: {_count_said(count(m))} (BL51 rule 2)")})
        elif len(winners) > 1:
            for m in winners:
                out_of_group.add(id(m))
                others = "; ".join(f"{x['target']}: {_count_said(count(x))}" for x in winners if x is not m)
                inactive.append({**m, "counted": count(m), "why": (f"ambiguous: {what}, and the counts do not choose (this link: "
                                                                    f"{_count_said(count(m))}; {others}); a person chooses one with "
                                                                    "`confirmed`, and it becomes active (BL51 rule 2)")})
    left = [e for e in left if id(e) not in out_of_group]

    out_deg: dict[str, int] = {}
    for e in left:
        out_deg[e["source"]] = out_deg.get(e["source"], 0) + 1

    def share(e: dict) -> float:
        c = count(e)
        if c and c["rows_with_value"] is None:
            return 1.0 if c["state"] == "holds" else 0.0
        return c["matched"] / c["rows_with_value"] if c and c["rows_with_value"] else 0.0

    def rank(e: dict) -> tuple:
        return (evidence(e), COUNTED_ORIGIN.get(e["rule"], 0), shape(e), share(e))

    paths = FilterPaths()
    active: list[dict] = []
    ordered = sorted(left, key=lambda e: (tuple(-x for x in rank(e)), -out_deg[e["source"]], e["source"], e["target"], e["columns"]))
    for e in ordered:
        same = next((x for x in active if x["source"] == e["source"] and x["target"] == e["target"]), None)
        clash = paths.clash(e["source"], e["target"])
        if same is not None:
            why = (f"a relationship between these two tables is already active ({same['source']}.{'+'.join(same['columns'])}: "
                   f"{said(same)}); this link: {said(e)} (BL51 rule 3)")
        elif clash:
            why = (f"{clash}; every active link there ranks at least as high by the counted rule, this link: {said(e)} (BL51 rule 3)")
        else:
            paths.add(e["source"], e["target"])
            active.append({**e, "counted": count(e), "why": f"active: {said(e)}; first on its path by the counted rule (BL51 rule 3)"})
            continue
        inactive.append({**e, "counted": count(e), "why": why})
    order = {id(e["rel"]): i for i, e in enumerate(es)}
    inactive.sort(key=lambda e: order[id(e["rel"])])
    return active, inactive


def counted_roles(plan: Plan, validation: dict | None = None) -> dict[str, str]:
    """table -> role, as analyze() gives it (for the shape rule of counted_forest)."""
    es = edges(plan, validation)
    nodes = sorted(t.name for t in plan.schema)
    _, _, und = _adjacency(plan, es)
    return {t: r["role"] for t, r in roles(plan, es, betweenness(nodes, und)).items()}


def counted_active_set(plan: Plan, es: list[dict], validation: dict | None, basis_plan: Plan | None = None,
                       basis: dict[int, Relationship] | None = None) -> tuple[list[dict], list[dict]] | None:
    """BL51's entry point: (active, inactive) by the counted rules when validate_plan's answer counted at least one of
    the edges' links; None otherwise (the caller keeps spanning_forest, exactly as before). `basis_plan`: the plan the
    validation was run on, when `plan` is the silver layer's carried copy (same relationships in the same order) or
    the gold views' plan (BL63). `basis`: id(relationship of `plan`) -> the relationship of `basis_plan` it was made
    from, for a plan whose relationships are not a copy in the same order (the gold views, DPM1); a relationship
    without one is not counted."""
    if not validation or not validation.get("relationships"):
        return None
    source = basis_plan or plan
    counts_of = link_counts(source, validation)
    basis = dict(basis or {})
    if not basis and basis_plan is not None and basis_plan is not plan and len(basis_plan.relationships) == len(plan.relationships):
        for carried, orig in zip(plan.relationships, basis_plan.relationships):
            basis[id(carried)] = orig
    counted = {}
    for e in es:
        r = basis.get(id(e["rel"]), e["rel"])
        c = counts_of.get(r.key)
        if c and c["state"] != "not_counted":
            counted[id(e["rel"])] = c
    if not counted:
        return None
    return counted_forest(plan, es, counted, basis, counted_roles(source, validation), source.keys)


def _forest_path(active: list[dict], a: str, b: str) -> list[str]:
    adj: dict[str, list[str]] = {}
    for e in active:
        adj.setdefault(e["source"], []).append(e["target"])
        adj.setdefault(e["target"], []).append(e["source"])
    prev = {a: None}
    q = deque([a])
    while q:
        v = q.popleft()
        if v == b:
            break
        for w in sorted(adj.get(v, [])):
            if w not in prev:
                prev[w] = v
                q.append(w)
    if b not in prev:
        return [a, b]
    path, v = [], b
    while v is not None:
        path.append(v)
        v = prev[v]
    return path[::-1]


def ambiguity(plan: Plan, es: list[dict], active: list[dict], inactive: list[dict]) -> dict:
    """Cycles (one per relationship the forest left out: the forest path between its ends plus the link itself) and
    the table pairs that therefore have more than one path — where a Power BI model would get ambiguous filter paths."""
    cycles, pairs = [], set()
    for e in inactive:
        path = _forest_path(active, e["source"], e["target"])
        cycle = path if path[-1] == e["source"] or path[0] == e["source"] else path + [e["source"]]
        cycles.append({"tables": path, "closed_by": f"{e['source']}.{'+'.join(e['columns'])} -> {e['target']} ({plan.label(e['rule'], e['source'])})"})
        for i in range(len(path)):
            for j in range(i + 1, len(path)):
                pairs.add(tuple(sorted((path[i], path[j]))))
    return {"cycles": cycles, "pairs_with_multiple_paths": [list(p) for p in sorted(pairs)][:50],
            "note": ("every relationship beyond a spanning forest closes a cycle; any two tables on a cycle can be reached two ways, "
                     "so a semantic model must leave one link on each cycle inactive" if cycles else "no cycles: every pair of connected tables has exactly one path")}


# ------------------------------------------------------------------ analysis ---------------------

def analyze(plan: Plan, validation: dict | None = None) -> dict:
    es = edges(plan, validation)
    nodes = sorted(t.name for t in plan.schema)
    out, inn, und = _adjacency(plan, es)
    bc = betweenness(nodes, und)
    pr = pagerank(nodes, out)
    role = roles(plan, es, bc)
    degree = {v: {"in": len(inn[v]), "out": len(out[v])} for v in nodes}
    central = sorted(nodes, key=lambda v: (-pr[v], -bc[v], -(degree[v]["in"] + degree[v]["out"]), v))[:10]
    # BL63: with validate_plan's counts the active set is the semantic model's (BL51's counted rules), so
    # analyze_schema and the model no longer differ; without counts the forest by certainty decides, as before.
    by_counts = counted_active_set(plan, es, validation)
    active, inactive = by_counts if by_counts is not None else spanning_forest(plan, es)
    amb = ambiguity(plan, es, active, inactive)
    if (validation or {}).get("path_agreement"):                    # GRAPH2b: only with the switch on (server.py)
        from . import path_agreement as _pa
        inactive = _pa.annotate(inactive, validation)
        amb = _pa.mark_cycles(amb, inactive, validation)

    def edge_view(e: dict) -> dict:
        return {k: v for k, v in e.items() if k != "rel"}
    counted_extra = {}
    if by_counts is not None:
        counted_extra["active_by_counts"] = {"rule": COUNTED_RULE, "relationships": len(active) + len(inactive)}
        if (warned := confirmed_without_match(plan, validation)):
            counted_extra["confirmed_without_match"] = warned
    return {
        "summary": (f"{len(nodes)} tables, {len(es)} relationships; roles: "
                    + ", ".join(f"{sum(1 for r in role.values() if r['role'] == k)} {k}" for k in ("fact", "dimension", "bridge", "isolated", "other") if any(r["role"] == k for r in role.values()))
                    + f"; {len(active)} relationships can be active at once, {len(inactive)} would be inactive"
                    + (" (chosen by validate_plan's counts, as in the semantic model)" if by_counts is not None else "")
                    + f"; {len(amb['cycles'])} cycle(s)"),
        **counted_extra,
        "weights": {k: v for k, v in WEIGHTS.items()},
        "roles": {v: role[v] for v in nodes},
        "centrality": {"top": [{"table": v, "pagerank": pr[v], "betweenness": bc[v], **degree[v], "role": role[v]["role"]} for v in central],
                       "degree": degree, "betweenness": bc, "pagerank": pr},
        "areas": communities(nodes, und, pr),
        "ambiguity": amb,
        "active_relationships": [edge_view(e) for e in active],
        "inactive_relationships": [edge_view(e) for e in inactive],
    }


# ------------------------------------------------------------------ weighted paths ---------------

def safest_path(plan: Plan, start: str, end: str, validation: dict | None = None, only: set[int] | None = None) -> list[dict] | None:
    """Dijkstra on cost = 1/certainty over the undirected graph; the steps with rule and certainty, or None. `only`
    (BL63): id()s of the relationships the path may use (the counted active set), or None for all."""
    es = edges(plan, validation)
    if only is not None:
        es = [e for e in es if id(e["rel"]) in only]
    _, _, und = _adjacency(plan, es)
    dist = {start: 0.0}
    prev: dict[str, tuple[str, dict] | None] = {start: None}
    todo = {start}
    done: set[str] = set()
    while todo:
        v = min(todo, key=lambda x: (dist[x], x))
        todo.discard(v)
        done.add(v)
        if v == end:
            break
        for w, e in sorted(und[v], key=lambda x: (x[0], x[1]["columns"])):
            if w in done:
                continue
            nd = dist[v] + e["cost"]
            if nd < dist.get(w, math.inf) - 1e-12:
                dist[w] = nd
                prev[w] = (v, e)
                todo.add(w)
    if end not in prev:
        return None
    steps, v = [], end
    while prev[v] is not None:
        u, e = prev[v]
        fwd = e["source"] == u
        steps.append({"from": u, "to": v, "rule": e["rule"], "certainty": e["certainty"], "cost": e["cost"],
                      "on": [f"{a} = {b}" for a, b in zip(e["columns"], e["target_columns"])] if fwd else [f"{b} = {a}" for a, b in zip(e["columns"], e["target_columns"])],
                      "direction": "many-to-one" if fwd else "one-to-many", "rel": e["rel"], "forward": fwd})
        v = u
    return steps[::-1]


# ------------------------------------------------------------------ link prediction --------------

def _type(c: str) -> str:
    return (c or "").lower().split("(")[0].strip()


def _type_similarity(a: str, b: str) -> float:
    a, b = _type(a), _type(b)
    if a == b:
        return 1.0
    ints = {"int", "integer", "bigint", "smallint", "tinyint", "int64", "long", "short"}
    texts = {"varchar", "nvarchar", "char", "nchar", "string", "text"}
    if a in ints and b in ints or a in texts and b in texts:
        return 0.8
    return 0.0


# Role words that name what a column points at without naming the table: `ship_to_id` holds an address, `manager_id` a
# person. Only for ranking candidates (never applied as a relationship); a match counts 0.6, less than the table's own
# name (a share of shared words, 1.0 for all) or an abbreviation of it (0.7).
ROLE_WORDS = [
    ({"ship", "shipping", "bill", "billing", "deliver", "delivery", "mail", "mailing", "postal", "invoice", "home"},
     {"address", "location", "site"}, "an address role (ship-to, bill-to, mail-to)"),
    ({"manager", "owner", "author", "creator", "created", "modified", "updated", "assignee", "assigned", "approver",
      "approved", "reviewer", "reporter", "supervisor", "requester", "rep", "agent", "seller", "buyer", "contact"},
     {"user", "employee", "staff", "person", "people", "member", "account"}, "a role held by a person"),
]
ROLE_MATCH = 0.6
CLOSURE_WEIGHT = 1.0          # times the certainty product of the two links that close the triangle
BRIDGE_PENALTY = 0.5          # the two tables are already joined through a line or junction table
FACT_TARGET_PENALTY = 0.5     # the target looks like a fact table (two or more references out, none in)
SECOND_LINK_PENALTY = 0.25    # the source already refers to this target through another column
EVIDENCE_WEIGHT = 3.0         # final score = score + EVIDENCE_WEIGHT * inclusion * min(1, distinct values / EVIDENCE_DISTINCT)
EVIDENCE_DISTINCT = 10


def _table_words(table: str) -> set[str]:
    return set(_words(table)) | {s for b in _singulars(table) for s in _words(b)}


def _name_similarity(column: str, table: str) -> float:
    stem, _ = _stem(column)
    words = set(stem) if stem else set(_words(column))
    tw = _table_words(table)
    if not words or not tw:
        return 0.0
    if any(_abbreviates(w, table) for w in words):
        return 0.7
    inter = words & tw
    return round(len(inter) / len(words | tw), 2) if inter else 0.0


def _role_similarity(column: str, table: str, key: str) -> tuple[float, str]:
    """(0.6, reason) when a role word of the column names what the target holds, judged by the target's name and the
    words of its key column (`ship_to_id` -> addresses keyed by `address_id`); (0.0, "") otherwise."""
    stem, _ = _stem(column)
    words = set(stem) if stem else set(_words(column))
    target_words = _table_words(table) | {s for w in _words(key) for s in _singulars(w)}
    for roles, nouns, why in ROLE_WORDS:
        if words & roles and target_words & nouns:
            return ROLE_MATCH, why
    return 0.0, ""


def _closure(out: dict[str, list[dict]], source: str, target: str) -> tuple[float, str]:
    """Weighted triangular closure: the strongest pair of existing links that would close a triangle with source -> target,
    scored by the product of their certainties. Two shapes: source -> B -> target (two hops), and source -> P <- target
    (both already point at the same parent: orders -> customers <- addresses makes orders.ship_to_id -> addresses likely)."""
    best, via = 0.0, ""
    for e in out[source]:
        for e2 in out[e["target"]]:
            if e2["target"] == target and e["certainty"] * e2["certainty"] > best:
                best, via = e["certainty"] * e2["certainty"], f"{source} -> {e['target']} -> {target}"
        for e2 in out[target]:
            if e2["target"] == e["target"] and e["certainty"] * e2["certainty"] > best:
                best, via = e["certainty"] * e2["certainty"], f"{source} -> {e['target']} <- {target}"
    return round(best, 4), via


def _penalties(out: dict[str, list[dict]], inn: dict[str, list[dict]], source: str, target: str) -> tuple[float, list[str]]:
    """What the plan's cardinalities say against source -> target: the two are already many-to-many through a line or
    junction table; the target is a fact table; the source already points at the target through another column."""
    total, why = 0.0, []
    bridges = sorted({e["source"] for e in inn[source]} & {e["source"] for e in inn[target]})
    if bridges:
        total += BRIDGE_PENALTY
        why.append(f"{bridges[0]} already joins {source} and {target} (many-to-many through it)")
    if len(out[target]) >= 2 and not inn[target]:
        total += FACT_TARGET_PENALTY
        why.append(f"{target} looks like a fact table ({len(out[target])} references out, none in)")
    already = [c for e in out[source] if e["target"] == target for c in e["columns"]]
    if already:
        total += SECOND_LINK_PENALTY
        why.append(f"{source} already refers to {target} through {', '.join(already)}")
    return total, why


def candidates(plan: Plan, limit: int = 50) -> list[dict]:
    """Columns that could point at another table's single-column key and are in no relationship yet, ranked without
    data. score = 3 x name + type + closure + 0.5 for a reference suffix - penalties, where
      name     the best of: the column's words against the target's name (the share of shared words), an abbreviation
               of it (0.7), or a role word that names what the target holds (0.6, ROLE_WORDS; judged by the target's
               name and its key column: `ship_to_id` -> addresses keyed by `address_id`)
      type     1.0 for the same type, 0.8 for the same family
      closure  the certainty product of the two links that would close a triangle (source -> B -> target, or
               source -> P <- target)
      penalty  0.5 when a line/junction table already joins source and target, 0.5 when the target is a fact table,
               0.25 when the source already refers to the target through another column."""
    es = edges(plan)
    out, inn, _ = _adjacency(plan, es)
    linked = {(e["source"], c.lower()) for e in es for c in e["columns"]}
    single = {t: cols[0] for t, (cols, _) in plan.keys.items() if len(cols) == 1}
    types = {(t.name, c.name): c.data_type for t in plan.schema for c in t.columns}
    pairs = list(single.items())
    from . import guid_keys
    if guid_keys.enabled():                                                    # GUID2: an alternate GUID key is a target too
        pairs += guid_keys.alternate_pairs(plan)
    found = []
    for t in plan.schema:
        key = {c.lower() for c in plan.keys.get(t.name, ([], ""))[0]}
        for c in t.columns:
            if c.name.lower() in key or (t.name, c.name.lower()) in linked:
                continue
            _, suffix = _stem(c.name)
            for target, tkey in pairs:
                if target == t.name:
                    continue
                ts = _type_similarity(c.data_type, types[(target, tkey)])
                if ts == 0.0:
                    continue
                direct = _name_similarity(c.name, target)
                role, role_why = _role_similarity(c.name, target, tkey)
                ns = max(direct, role)
                if ns == 0.0 and not suffix and c.name.lower() != tkey.lower():
                    continue                                                   # a plain attribute of the same type: not a candidate
                closure, via = _closure(out, t.name, target)
                penalty, against = _penalties(out, inn, t.name, target)
                score = round(3 * ns + ts + CLOSURE_WEIGHT * closure + (0.5 if suffix else 0.0) - penalty, 2)
                basis = "" if not ns else ("role word" if role > direct else "abbreviation" if direct == 0.7 else "name")
                found.append({"source": t.name, "source_cols": [c.name], "target": target, "target_cols": [tkey], "score": score,
                              "name_similarity": ns, "name_basis": basis, "type_similarity": ts,
                              "triangular_closure": bool(closure), "closure": closure, "closure_via": via, "penalties": against,
                              "why": (f"{t.name}.{c.name} ({_type(c.data_type)}) is in no relationship and matches the type of {target}.{tkey}"
                                      + (f"; its name resembles {target} ({ns})" if ns and basis != "role word" else "")
                                      + (f"; {role_why} ({ns})" if basis == "role word" else "")
                                      + (f"; closes a triangle {via} (certainty {closure})" if closure else "")
                                      + "".join(f"; but {a}" for a in against))})
    found.sort(key=lambda f: (-f["score"], f["source"], f["source_cols"], f["target"]))
    return found[:limit]


REFERENCE_LIKE = 0.5       # LINK1: the name score from which an unlinked column with a reference suffix reads as a reference


def unlinked_references(plan: Plan) -> list[dict]:
    """LINK1: the columns that look like references and are in no relationship, by names only (no rows read):
    {"table", "column", "targets": [table, ...], "why"}. A column looks like a reference when it carries a reference
    suffix (`ship_to_id`, `CustomerNo`; a Salesforce `__c` aside) and its name resembles a table with a single key
    (candidates(): the column's words, an abbreviation or a role word, score REFERENCE_LIKE or more), when its whole name
    is a table's name, alone or with `number` (`Customer` next to customers), or when plan.proposed holds it (a link the
    rows proposed, not applied). Ambiguous columns are left out: plan.ambiguous lists them already. Nothing here is a
    link; it says what is open."""
    amb = {(a["table"], a["column"].lower()) for a in plan.ambiguous}
    linked = {(r.source, c.lower()) for r in plan.relationships for c in r.source_cols}
    out: dict[tuple[str, str], dict] = {}

    def add(table: str, column: str, target: str, why: str) -> None:
        k = (table, column.lower())
        if k in amb or k in linked:
            return
        e = out.setdefault(k, {"table": table, "column": column, "targets": [], "why": why})
        if target not in e["targets"]:
            e["targets"].append(target)
    for c in candidates(plan, 500):
        name = re.sub(r"__c$", "", c["source_cols"][0], flags=re.I)       # a Salesforce custom field: ERP_Customer_No__c
        _, suffix = _stem(name)
        ns = max(c["name_similarity"], _name_similarity(name, c["target"]))
        whole = bool(_tn_forms(_norm(name)) & _bases(c["target"]))       # `customer` next to customers
        if whole or (ns >= REFERENCE_LIKE and suffix):
            add(c["source"], c["source_cols"][0], c["target"], f"its name is {c['target']}'s name" if whole else
                f"its name resembles {c['target']} ({c['name_basis']})")
    for x in plan.proposed or []:
        if len(x.get("source_cols") or []) == 1:
            add(x["source"], x["source_cols"][0], x["target"], x.get("reason") or "proposed, not applied")
    return sorted(out.values(), key=lambda e: (e["table"], e["column"]))


def evidence_strength(ev: dict | None) -> float:
    """Inclusion damped by how many distinct values back it: 100% of two distinct values proves little."""
    if not ev or not ev.get("inclusion"):
        return 0.0
    return round(ev["inclusion"] * min(1.0, (ev.get("distinct_values") or 0) / EVIDENCE_DISTINCT), 4)


# n105: before the exact join count, a pair that certainly gives zero matches is dropped and listed with its reason.
# Two rules, and a pair is kept whenever a rule cannot decide (a type outside these families, a min/max not read).
#   types   the two types belong to families that never compare equal. Text, numbers, dates and binary convert into each
#           other implicitly in T-SQL and Spark SQL ('5' = 5 matches), so the only families held apart are a GUID against
#           a number, a date/time or a boolean, and a boolean against a date/time (no conversion between them in T-SQL's
#           chart; Spark refuses the comparison). candidates() already requires the same type or the same int/text
#           family, so on its own candidates this rule is a guard and drops nothing; it decides only if ranking loosens.
#   ranges  both columns are numbers and [min, max] of the column and of the key do not overlap. One MIN/MAX query per
#           column, read once per call and reused for every pair that column is in. Text and dates are not compared:
#           collations and driver types make a client-side order unsafe.
# A dropped pair still uses one place of `check`, so a call never runs more join counts than it did before n105.
_FAMILIES = {
    "number": {"int", "integer", "bigint", "smallint", "tinyint", "int64", "int32", "int16", "long", "short", "byte",
               "decimal", "numeric", "money", "smallmoney", "number", "float", "real", "double", "float64", "float32"},
    "datetime": {"date", "datetime", "datetime2", "smalldatetime", "datetimeoffset", "time", "timestamp", "timestamp_ntz",
                 "timestamp_ltz"},
    "boolean": {"bit", "boolean", "bool"},
    "guid": {"uniqueidentifier", "uuid"},
}
_NEVER_EQUAL = {frozenset(p) for p in (("guid", "number"), ("guid", "datetime"), ("guid", "boolean"), ("boolean", "datetime"))}


def _family(data_type: str | None) -> str | None:
    t = _type(data_type or "")
    return next((f for f, names in _FAMILIES.items() if t in names), None)


def _types_never_match(a: str | None, b: str | None) -> bool:
    fa, fb = _family(a), _family(b)
    return fa is not None and fb is not None and frozenset((fa, fb)) in _NEVER_EQUAL


def range_sql(schema: str, table: str, column: str, dialect=None) -> str:
    """One aggregate over one column: its smallest and largest value. Read-only."""
    from .dialects import TSQL
    d = dialect or TSQL
    return f"SELECT MIN({d.quote(column)}) AS min_value, MAX({d.quote(column)}) AS max_value FROM {d.table(schema, table)}"


def _number(v):
    from decimal import Decimal, InvalidOperation
    if v is None or isinstance(v, bool):
        return None
    try:
        n = Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        return None
    return n if n.is_finite() else None


class _Prefilter:
    """The two rules for one suggest() call, with each column's min/max read at most once."""

    def __init__(self, plan: Plan, execute, dialect):
        self.schema, self.execute, self.dialect = plan.schema.schema, execute, dialect
        self.types = {(t.name, c.name.lower()): c.data_type for t in plan.schema for c in t.columns}
        self.ranges: dict[tuple[str, str], tuple | None] = {}
        self.range_queries = 0

    def _range(self, table: str, column: str):
        k = (table, column.lower())
        if k not in self.ranges:
            self.range_queries += 1
            try:
                rows = list(self.execute(range_sql(self.schema, table, column, self.dialect)))
                row = rows[0] if rows else {}
                lo, hi = _number(row.get("min_value")), _number(row.get("max_value"))
                self.ranges[k] = (lo, hi) if lo is not None and hi is not None else None
            except Exception:                                             # not readable: the pair is kept and counted
                self.ranges[k] = None
        return self.ranges[k]

    def reason(self, cand: dict) -> str | None:
        """Why the pair certainly has zero matches, or None to count it."""
        s, sc, t, tc = cand["source"], cand["source_cols"][0], cand["target"], cand["target_cols"][0]
        st, tt = self.types.get((s, sc.lower())), self.types.get((t, tc.lower()))
        if _types_never_match(st, tt):
            return f"types never compare equal ({_type(st)} against {_type(tt)})"
        if _family(st) != "number" or _family(tt) != "number":
            return None
        a, b = self._range(s, sc), self._range(t, tc)
        if a is None or b is None or (a[1] >= b[0] and b[1] >= a[0]):
            return None
        return "value ranges do not overlap"                    # n107: no row values (min/max) in the answer


def suggest(plan: Plan, execute=None, check: int = 15, limit: int = 50) -> dict:
    """Candidates, and for the best `check` of them the inclusion evidence from the data when `execute` is given.
    After the check the order is by final_score = score + 3 x inclusion x min(1, distinct values / 10), so the data and
    the names decide together. Nothing is applied: each suggestion carries a ready `confirmed` entry. With data, a pair
    that certainly gives zero matches (_Prefilter) is not counted: it leaves the candidates and is listed under
    `dropped` with its reason."""
    from . import evidence
    from .dialects import of as dialect_of
    cands = candidates(plan, limit)
    checked = counted = 0
    pre = _Prefilter(plan, execute, dialect_of(execute)) if execute is not None else None
    dropped: list[str] = []
    kept: list[dict] = []
    for cand in cands:
        cand["confirmed"] = {"source": cand["source"], "source_cols": cand["source_cols"], "target": cand["target"], "target_cols": cand["target_cols"]}
        if execute is not None and checked < check:
            checked += 1
            why = pre.reason(cand)
            if why:
                dropped.append(f"{cand['source']}.{cand['source_cols'][0]} -> {cand['target']}.{cand['target_cols'][0]}: {why}")
                continue
            counted += 1
            rows = list(execute(evidence.inclusion_sql(plan.schema.schema, cand["source"], cand["source_cols"][0], cand["target"], cand["target_cols"][0],
                                                       dialect_of(execute))))
            row = rows[0] if rows else {}
            with_value, matched, distinct = (evidence._int(row.get(k)) for k in ("with_value", "matched", "distinct_values"))
            cand["evidence"] = {"rows_with_value": with_value, "matched": matched, "distinct_values": distinct,
                                "inclusion": round(matched / with_value, 4) if with_value else None,
                                "verdict": ("every value exists in the target key" if with_value and matched == with_value else
                                            "no rows with a value" if not with_value else f"{with_value - matched} row(s) whose value is not in the target key")}
        if execute is not None:
            cand["final_score"] = round(cand["score"] + EVIDENCE_WEIGHT * evidence_strength(cand.get("evidence")), 2)
        kept.append(cand)
    cands = kept
    if execute is not None:
        cands.sort(key=lambda c: (-c["final_score"], -c["score"], c["source"], c["source_cols"], c["target"]))
    out = {"candidates": cands, "checked_against_data": checked}
    note = ("Suggestions only: nothing is applied. Pass the `confirmed` entry of the one you accept to plan_backend or "
            "create_backend. Inclusion = share of non-NULL values of the column that exist in the target key; 100% with "
            "many distinct values is strong evidence, 100% with two distinct values is not. After the data check the "
            "order is by final_score, which adds the inclusion (damped below ten distinct values) to the name score.")
    if execute is not None:
        out.update({"join_counts": counted, "range_queries": pre.range_queries, "dropped_count": len(dropped), "dropped": dropped})
        note += (" Before counting, a pair that certainly has zero matches is dropped and listed under `dropped` with its "
                 "reason: types that never compare equal, or number ranges (one MIN/MAX per column) that do not overlap; "
                 "a pair is kept whenever a type is unknown or a min/max cannot be read. A dropped pair uses a place of `check`.")
    out["note"] = note
    return out
