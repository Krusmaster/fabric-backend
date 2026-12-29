"""Domain drafts: the plan's graph split into proposed domains (domain-driven design), each a candidate data product
with an Open Data Contract Standard (ODCS) v3.2.0 contract written from the plan.

How the split is made (round n56, after feedback from an architect with DDD experience):
- The graph is the plan's tables with a key and its relationships. Each relationship is weighted by how sure the
  engine is of it: declared (R0), confirmed by the caller or from the SAP pack 1.0, R1 0.9, R2 and R3 0.8, R4 0.5,
  an extended join (a unique non-key column, a validity period) 0.6 or 0.4. validate_plan's counts, when given, are
  shown beside each relationship and change no weight (FIX6), so a domain has the same tables, name and contract id
  before and after the rows are counted. Coupling through the keys is the one
  criterion of Service Cutter's list (https://github.com/ServiceCutter/ServiceCutter/wiki) a schema alone can show.
- Aggregates first: a table whose key holds its reference to a parent (order_items -> orders, VBAP -> VBAK) is kept
  with that parent, so a header and its items are never proposed in two domains. A key that holds references to several
  tables (stock_levels: a warehouse and a product) is kept with one of them only by a stated rule (closest()); when no
  rule decides, the table follows them if they are in one domain, and is otherwise left out with a question (FIX6).
- Communities are found with a small Leiden-style method (Traag, Waltman & van Eck 2019,
  https://arxiv.org/abs/1810.08473): local moving on modularity, a refinement that keeps every community connected
  (the property Leiden adds over Louvain), aggregation, repeated until nothing moves. Nodes are visited in name order
  and ties go to the lower community name, so the same schema always gives the same proposal; there is no randomness.
- SAP tables: a community that holds a whole process (finance: accounting and general ledger) and also a role that is no
  part of it (the customer master, reached through the company code) is cut between the two (_by_process, FIX6).
- Honest about what it cannot place: a table without a key cannot carry a uniqueness promise and is "unassigned" (with
  the domain it points at, if any); a group below MIN_TABLES tables is "unassigned" too rather than a domain of one.
- Names: a knowledge pack that names its tables' areas (the younium_salesforce pack: customers, subscriptions,
  billing, product catalog, sales; round n72) names a domain after the area most of its tables are in, or the two
  biggest; SAP tables the pack recognises are named after their part of order-to-cash ("order-to-cash" itself when a
  domain holds sales documents, deliveries and billing) (public SAP knowledge: sales
  documents, deliveries, billing, customer master, material master, organisation), and since round SAPD1 of
  procure-to-pay ("procure-to-pay" when a domain holds purchasing and supplier invoices), finance ("finance" for
  accounting and general ledger together), controlling and pricing; otherwise the longest common
  name prefix of the domain's tables; otherwise the table the others point at most.
- Relationships between two domains are the interfaces between the data products: the consuming side holds the
  reference, the providing side owns the key.

Pure Python without dependencies, so /check's engine in the browser (Pyodide) can call `propose_from_check(result)`
on the result of browser_check.analyze. Nothing here creates a Fabric domain: that is POST /v1/admin/domains, which
needs a Fabric administrator and Tenant.ReadWrite.All; the customer's admin creates domains from this proposal.
"""
from __future__ import annotations

import re

from .codegen import one_line as _one_line

ODCS_VERSION = "v3.2.0"
MIN_TABLES = 2
RESOLUTION = 1.0
WEIGHTS = {"R0": 1.0, "confirmed": 1.0, "SAP pack": 1.0, "R1": 0.9, "R2": 0.8, "R3": 0.8, "R4": 0.5}
EXTENDED_WEIGHTS = {"unique": 0.6, "key": 0.6, "valid_on": 0.4}

# Public SAP ERP tables by their part of order-to-cash (SD and its master data), as named in SAP's own documentation;
# and, since round SAPD1, of procure-to-pay, finance and pricing (the SAP pack's modules of those names).
SAP_AREAS = {
    "sales documents": ("VBAK", "VBAP", "VBEP", "VBPA", "VBFA", "VBUK", "VBUP", "VBKD"),
    "deliveries": ("LIKP", "LIPS"),
    "billing": ("VBRK", "VBRP"),
    "customer master": ("KNA1", "KNVV", "KNB1", "KNVK", "KNVP", "ADRC", "ADR2", "ADR6", "BUT000", "BUT020", "BUT050",
                        "BUT100", "CVI_CUST_LINK"),
    "material master": ("MARA", "MAKT", "MARC", "MVKE", "MARD"),
    "organisation": ("T001", "TVKO", "TVTW", "TSPA", "T001W", "T024E"),
    "purchasing": ("EBAN", "EKKO", "EKPO", "EKET", "EKBE"),
    "supplier invoices": ("RBKP", "RSEG"),
    "supplier master": ("LFA1", "LFB1", "LFM1", "CVI_VEND_LINK"),
    "accounting": ("BKPF", "BSEG", "ACDOCA", "BSID", "BSAD", "BSIK", "BSAK"),
    "general ledger": ("T004", "SKA1", "SKB1"),
    "controlling": ("TKA01", "CSKS", "CEPC"),
    "pricing": ("KONV", "PRCD_ELEMENTS", "KONH", "KONP", "T685"),
}
_SAP_AREA = {t: a for a, ts in SAP_AREAS.items() for t in ts}
_O2C_AREAS = ("sales documents", "deliveries", "billing", "customer master", "material master", "organisation")
# A domain that holds all the areas of one process is named after the process, the first that fits.
SAP_PROCESSES = {
    "order-to-cash": ("sales documents", "deliveries", "billing"),
    "procure-to-pay": ("purchasing", "supplier invoices"),
    "finance": ("accounting", "general ledger"),
}
# FIX6: the other roles a process's own domain can hold. Everything refers to the company code (T001), so the links alone
# can pull the customers into finance; which roles belong together is public knowledge, and no count is needed for it.
_WITH_PROCESS = {
    "order-to-cash": ("customer master", "material master", "organisation"),
    "procure-to-pay": ("supplier master", "material master", "organisation"),
    "finance": ("controlling", "organisation"),
}


# ------------------------------------------------------------------ the graph -------------------------------------

def _graph(tables: list[str], rels: list[dict]) -> dict[str, dict[str, float]]:
    g: dict[str, dict[str, float]] = {t: {} for t in tables}
    for r in rels:
        a, b = r["source"], r["target"]
        if a == b or a not in g or b not in g:
            continue
        g[a][b] = g[a].get(b, 0.0) + r["weight"]
        g[b][a] = g[b].get(a, 0.0) + r["weight"]
    return g


def _components(nodes: list[str], g: dict[str, dict[str, float]]) -> list[list[str]]:
    inside, seen, out = set(nodes), set(), []
    for n in sorted(nodes):
        if n in seen:
            continue
        stack, comp = [n], []
        seen.add(n)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y in sorted(g[x]):
                if y in inside and y not in seen:
                    seen.add(y)
                    stack.append(y)
        out.append(sorted(comp))
    return out


def _local_moving(g: dict[str, dict[str, float]], comm: dict[str, str], gamma: float) -> bool:
    """Move each node to the neighbouring community with the largest modularity gain, in name order, until stable."""
    deg = {n: sum(w.values()) for n, w in g.items()}
    m2 = sum(deg.values())
    if m2 == 0:
        return False
    tot: dict[str, float] = {}
    for n, c in comm.items():
        tot[c] = tot.get(c, 0.0) + deg[n]
    moved_any, moved = False, True
    while moved:
        moved = False
        for n in sorted(g):
            here = comm[n]
            links: dict[str, float] = {}
            for y, w in g[n].items():
                if y != n:
                    links[comm[y]] = links.get(comm[y], 0.0) + w
            tot[here] -= deg[n]
            best, gain = here, links.get(here, 0.0) - gamma * tot[here] * deg[n] / m2
            for c in sorted(links):
                v = links[c] - gamma * tot[c] * deg[n] / m2
                if v > gain + 1e-12:
                    best, gain = c, v
            tot[best] = tot.get(best, 0.0) + deg[n]
            if best != here:
                comm[n], moved, moved_any = best, True, True
    return moved_any


def leiden(g: dict[str, dict[str, float]], gamma: float = RESOLUTION) -> list[list[str]]:
    """Communities of an undirected weighted graph, each connected; deterministic. A compact Leiden-style method:
    local moving, refinement into connected parts, aggregation, repeated on the aggregate graph until nothing moves."""
    members = {n: [n] for n in g}                         # aggregate node -> original nodes
    graph = {n: dict(w) for n, w in g.items()}
    while True:
        comm = {n: n for n in graph}
        if not _local_moving(graph, comm, gamma):
            break
        # refinement: a community whose members are not connected becomes one community per connected part
        groups: dict[str, list[str]] = {}
        for n, c in comm.items():
            groups.setdefault(c, []).append(n)
        parts = [p for c in sorted(groups) for p in _components(groups[c], graph)]
        if len(parts) == len(graph):
            break
        name = {n: min(x for m in p for x in members[m]) for p in parts for n in p}
        new: dict[str, dict[str, float]] = {name[p[0]]: {} for p in parts}
        for a, ws in graph.items():
            for b, w in ws.items():
                new[name[a]][name[b]] = new[name[a]].get(name[b], 0.0) + w   # inside a part: a self-loop, so degrees keep it
        members = {name[p[0]]: sorted(x for m in p for x in members[m]) for p in parts}
        graph = new
    out = [sorted(ms) for ms in members.values()]
    return sorted(out, key=lambda c: (-len(c), c[0].lower()))


# ------------------------------------------------------------------ names -----------------------------------------

def _sap_base(table: str) -> str | None:
    u = table.upper()
    for t in sorted(_SAP_AREA, key=len, reverse=True):
        if u == t or u.endswith("_" + t):
            return t
    return None


def _words(name: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower()) if w]


def _common_prefix(names: list[str], skip: int) -> list[str]:
    ws = [_words(n)[skip:] for n in names]
    out = []
    for parts in zip(*ws):
        if len(set(parts)) != 1:
            break
        out.append(parts[0])
    return out


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "domain"


def pack_areas(match) -> dict[str, str]:
    """{schema table: area} from a knowledge pack's match of the schema (sap_pack.Match), for the tables whose pack entry
    names an area (the younium_salesforce pack: customers, subscriptions, billing, product catalog, sales). Round n72."""
    if match is None:
        return {}
    from . import sap_pack
    pack = sap_pack.load(match.pack)
    return {t: pack["tables"][n]["area"] for t, n in match.tables.items() if pack["tables"][n].get("area")}


def _name(tables: list[str], g: dict[str, dict[str, float]], into: dict[str, float], schema_prefix: int,
          pack_area: dict[str, str] | None = None) -> tuple[str, str]:
    if pack_area and sum(1 for t in tables if t in pack_area) * 2 > len(tables):
        # a pack that names its tables' areas (round n72): the area most of the domain's tables are in, or the two biggest
        areas: dict[str, int] = {}
        for t in tables:
            if t in pack_area:
                areas[pack_area[t]] = areas.get(pack_area[t], 0) + 1
        top = sorted(areas, key=lambda a: (-areas[a], a))
        name = top[0] if len(top) == 1 or areas[top[1]] * 2 < areas[top[0]] else f"{top[0]} and {top[1]}"
        return name, f"the knowledge pack's areas of the tables: {', '.join(f'{areas[a]} table(s) of {a}' for a in top)}"
    areas = {}
    for t in tables:
        a = _SAP_AREA.get(_sap_base(t) or "")
        if a:
            areas[a] = areas.get(a, 0) + 1
    if areas and sum(areas.values()) * 2 > len(tables):
        top = sorted(areas, key=lambda a: (-areas[a], list(SAP_AREAS).index(a)))
        process = next((p for p, need in SAP_PROCESSES.items() if set(need) <= set(areas)), None)
        if process:
            name = process
        else:
            name = top[0] if len(top) == 1 or areas[top[1]] * 2 < areas[top[0]] else f"{top[0]} and {top[1]}"
        together = ""
        if process:
            need = SAP_PROCESSES[process]
            together = f" ({', '.join(need[:-1])} and {need[-1]} together)"
        head = "SAP order-to-cash" if set(areas) <= set(_O2C_AREAS) else (f"SAP {process}" if process else "SAP")
        return name, (f"{head}{together}: {', '.join(f'{areas[a]} table(s) of {a}' for a in top)} (public SAP table roles; "
                      "the SAP pack recognised them)")
    pre = _common_prefix(tables, schema_prefix)
    if pre and len("_".join(pre)) >= 3:
        return "_".join(pre), f"the tables share the name prefix {'_'.join(pre)!r}"
    hub = sorted(tables, key=lambda t: (-into.get(t, 0.0), -sum(g[t].values()), t.lower()))[0]
    return hub, f"{hub} is the table the others in the domain point at most"


# ------------------------------------------------------------------ the proposal ----------------------------------

def _weight(rule: str, kind: str | None = None) -> float:
    if rule not in WEIGHTS and rule.endswith(" pack"):          # a pack's own name, as /check's result shows it (n79)
        rule = "SAP pack"
    return EXTENDED_WEIGHTS.get(kind, 0.4) if kind else WEIGHTS.get(rule, 0.5)


def _and(names) -> str:
    names = list(names)
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def _names(table: str, other: str) -> bool:
    """Whether `table`'s name holds the other's (`user_roles`: users and roles), or a word that abbreviates it."""
    from .infer import _abbreviates, _bases, _content_words, _norm, _own_name
    mine = _norm(_own_name(table))
    return any(len(b) > 2 and b in mine for b in _bases(other)) or any(_abbreviates(w, other) for w in _content_words(table))


def closest(table: str, refs: dict[str, list[list[str]]], points: set[tuple], areas: dict[str, str]) -> tuple[str, str] | None:
    """FIX6: which of several tables `table` is a part of, when its key holds a reference to each. `refs`: {target: the
    lists of columns that refer to it}; `points`: (source, target, columns) of the plan's links. The rules, in order:
      1. one target holds the others: its reference has all their columns and more (VBEP: VBAP before VBAK), or it
         points at them itself with the same columns (an order line's customer is the order's customer);
      2. the knowledge pack, or SAP's public table roles, puts the table in the area of exactly one target (MARC: MARA);
      3. the table is named after one target and no other (order_details: orders).
    None when no rule decides. Never the first name in the alphabet, which is what decided before."""
    from .infer import _starts_with
    low = {t: [tuple(c.lower() for c in cs) for cs in css] for t, css in refs.items()}

    def holds(x: str, y: str) -> bool:
        return any(set(b) < set(a) for a in low[x] for b in low[y]) or any((x, y, b) in points for b in low[y])
    first = [x for x in refs if all(holds(x, y) for y in refs if y != x)]
    if len(first) == 1:
        return first[0], f"{first[0]} leads to {_and(sorted((y for y in refs if y != first[0]), key=str.lower))} itself"

    def area(t: str) -> str | None:
        return areas.get(t) or _SAP_AREA.get(_sap_base(t) or "")
    same = [x for x in refs if area(table) and area(x) == area(table)]
    if len(same) == 1:
        return same[0], f"both are {area(table)} tables"
    named = [x for x in refs if _starts_with(table, x)]
    if len(named) == 1 and not any(_names(table, y) for y in refs if y != named[0]):
        return named[0], f"{table} is named after {named[0]} alone"
    return None


def _place(comms: list[list[str]], g: dict[str, dict[str, float]], between: dict[str, set[str]]) -> tuple[list[list[str]], set[str]]:
    """FIX6: (the communities, the tables left out). A table no rule could place (`between`: {table: the roots it refers
    to}) goes where its targets are when they are in one community, and is otherwise left out for a person to place.
    A community that lost one is cut into its connected parts, so no two tables stay together only through it."""
    if not between:
        return comms, set()
    at = {n: i for i, c in enumerate(comms) for n in c}
    was = {t: at.pop(t) for t in between if t in at}
    left = sorted(was)
    while (sure := [t for t in left if len({at.get(x, -1) for x in between[t]}) == 1 and at.get(min(between[t])) is not None]):
        for t in sure:
            at[t] = at[min(between[t])]
        left = [t for t in left if t not in at]
    out = []
    for i, c in enumerate(comms):
        now = sorted(n for n, k in at.items() if k == i)
        out += [now] if set(c) <= set(now) else _components(now, g)
    return [c for c in out if c], set(left)


def _by_process(comms: list[list[str]], agg: dict[str, str], g: dict[str, dict[str, float]]) -> list[list[str]]:
    """FIX6: a community that holds a whole SAP process (accounting and general ledger: finance) and also tables of a role
    that is no part of it (the customer master) is cut between them, when each part is connected and large enough."""
    inside: dict[str, list[str]] = {}
    for t, r in agg.items():
        inside.setdefault(r, []).append(t)
    out = []
    for c in comms:
        area = {t: _SAP_AREA.get(_sap_base(t) or "") for r in c for t in inside.get(r, [])}
        held = [p for p, need in SAP_PROCESSES.items() if set(need) <= set(area.values())]
        own = {a for p in held for a in SAP_PROCESSES[p] + _WITH_PROCESS[p]}
        apart = [r for r in c if held and area.get(r) and area[r] not in own]
        rest = [r for r in c if r not in apart]
        parts = [apart, rest]
        if apart and rest and all(len(_components(p, g)) == 1 and sum(len(inside[r]) for r in p) >= MIN_TABLES for p in parts):
            out += parts
        else:
            out.append(c)
    return out


def propose(tables: list[dict], relationships: list[dict], validation: dict | None = None,
            gamma: float = RESOLUTION, areas: dict[str, str] | None = None, label=None) -> dict:
    """Domains from plain data, the form both the plan and /check's result give:
    tables [{"name", "key": [cols]}], relationships [{"source", "source_cols", "target", "target_cols", "rule", "kind"?}],
    validation: validate_plan's output (optional), areas: {table: area} a knowledge pack gave (pack_areas), used for the
    domains' names, label: the rule as a person reads it in the reasons (Plan.label; n79), the `rule` fields keep the
    plan's. Returns {"domains", "unassigned", "interfaces", "method"}, and "questions" when a table stands between two
    domains and no rule says which it belongs with."""
    label = label or (lambda rule: rule)
    checks = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r for r in (validation or {}).get("relationships", [])}
    keyed = sorted((t["name"] for t in tables if t.get("key")), key=str.lower)
    keyless = sorted((t["name"] for t in tables if not t.get("key")), key=str.lower)
    rels = []
    for r in relationships:
        chk = checks.get((r["source"], tuple(c.lower() for c in r["source_cols"]), r["target"]))
        rels.append({**r, "weight": round(_weight(r.get("rule", ""), r.get("kind")), 3),
                     **({"check": chk["verdict"]} if chk else {})})
    # aggregates first (DDD, and Service Cutter's identity and lifecycle): a table whose key holds its reference to a
    # parent (order_items -> orders, VBAP -> VBAK, MAKT -> MARA) lives and dies with that parent, so it is never split from it
    key_of = {t["name"]: [c.lower() for c in t.get("key") or []] for t in tables}
    held: dict[str, dict[str, list[list[str]]]] = {}       # table -> the tables its key refers to, by which columns
    for r in sorted(rels, key=lambda r: (r["source"].lower(), r["target"].lower())):
        k, cols = key_of.get(r["source"], []), [c.lower() for c in r["source_cols"]]
        if (not r.get("extended") and r["source"] != r["target"] and r["target"] in key_of and key_of[r["target"]]
                and set(cols) <= set(k) and len(k) > len(cols)):
            held.setdefault(r["source"], {}).setdefault(r["target"], []).append(r["source_cols"])
    points = {(r["source"], r["target"], tuple(c.lower() for c in r["source_cols"])) for r in rels if not r.get("extended")}
    parent: dict[str, tuple[str, str]] = {}
    between: dict[str, list[str]] = {}                     # FIX6: no rule says which of these it is a part of
    for t, refs in held.items():
        to, why = (next(iter(refs)), "") if len(refs) == 1 else closest(t, refs, points, areas or {}) or (None, "")
        if to is None:
            between[t] = list(refs)
            continue
        parent[t] = (to, f"part of {to}'s aggregate: its key {'+'.join(key_of[t])} holds the reference {'+'.join(refs[to][0])}"
                     + (f" (its key also refers to {_and(x for x in refs if x != to)}; {to} because {why})" if why else ""))

    def root(t: str, seen=()) -> str:
        return t if t not in parent or t in seen else root(parent[t][0], seen + (t,))
    agg = {t: root(t) for t in keyed}
    ag_rels = [{**r, "source": agg.get(r["source"], r["source"]), "target": agg.get(r["target"], r["target"])} for r in rels]
    g0 = _graph(sorted(set(agg.values()), key=str.lower), ag_rels)
    g = _graph(keyed, rels)
    into: dict[str, float] = {}
    for r in rels:
        if r["source"] in g and r["target"] in g:
            into[r["target"]] = into.get(r["target"], 0.0) + r["weight"]
    all_names = [t["name"] for t in tables]
    first = {(_words(n) or [""])[0] for n in all_names}
    schema_prefix = 1 if len(first) == 1 and len(all_names) > 1 and len(next(iter(first))) <= 4 else 0  # sap_, a system prefix

    domains, unassigned, where = [], [], {}
    groups, asked = _place(_by_process(leiden(g0, gamma), agg, g0), g0, {t: {root(x) for x in ts} for t, ts in between.items()})
    waits = {t for t in keyed if agg[t] in asked}
    found = [sorted((t for t in keyed if agg[t] in c), key=str.lower) for c in groups]
    for comm in sorted(found, key=lambda c: (-len(c), c[0].lower())):
        if len(comm) < MIN_TABLES:
            for t in comm:
                unassigned.append({"table": t, "reason": "linked to no other table with a key" if not g[t]
                                   else f"linked only to {_and(sorted(g[t], key=str.lower))}, which waits for your answer" if set(g[t]) <= waits
                                   else f"a group of {len(comm)} table(s), below the {MIN_TABLES} a domain needs"})
            continue
        name, why = _name(comm, g, into, schema_prefix, areas)
        domains.append({"name": name, "slug": _slug(name), "name_reason": why, "tables": comm})
    seen: dict[str, int] = {}
    for d in domains:                                     # two domains with one name get a number, in order
        seen[d["slug"]] = seen.get(d["slug"], 0) + 1
        if seen[d["slug"]] > 1:
            d["name"] += f" {seen[d['slug']]}"; d["slug"] += f"_{seen[d['slug']]}"
    for d in domains:
        for t in d["tables"]:
            where[t] = d["slug"]
    for d in domains:
        d["reasons"] = {}
        for t in d["tables"]:
            inner = sorted((r for r in rels if (r["source"] == t and where.get(r["target"]) == d["slug"] and r["target"] != t)
                            or (r["target"] == t and where.get(r["source"]) == d["slug"] and r["source"] != t)),
                           key=lambda r: (-r["weight"], r["source"].lower(), r["target"].lower()))
            r = inner[0]
            how = f"{r['source']}.{'+'.join(r['source_cols'])} → {r['target']} ({label(r.get('rule')) if r.get('rule') else r.get('kind')}, weight {r['weight']})"
            d["reasons"][t] = (parent[t][1] + "; " if t in parent else f"between {_and(between[t])}, which are in this domain too: "
                               f"its key {'+'.join(key_of[t])} holds a reference to each; " if t in between else "") + f"{len(inner)} relationship(s) inside the domain; strongest: {how}"
    for t in keyless:
        points = sorted({where[r["target"]] for r in rels if r["source"] == t and r["target"] in where})
        unassigned.append({"table": t, "reason": "no key: a contract cannot promise its rows are unique"
                           + (f"; it points at {', '.join(points)}, place it there by hand if it belongs" if points else "")})
    interfaces = []
    for r in rels:
        a, b = where.get(r["source"]), where.get(r["target"])
        if a and b and a != b:
            interfaces.append({"consumer": a, "provider": b, "source": r["source"], "source_cols": r["source_cols"],
                               "target": r["target"], "target_cols": r["target_cols"], "rule": r.get("rule") or r.get("kind"),
                               "weight": r["weight"], **({"check": r["check"]} if "check" in r else {})})
    interfaces.sort(key=lambda i: (i["consumer"], i["provider"], i["source"].lower(), i["target"].lower()))
    questions = []
    names = {d["slug"]: d["name"] for d in domains}
    for t in sorted(asked, key=str.lower):
        options = [{"table": x, "domain": names.get(where.get(x))} for x in between[t]]
        with_it = [x for x in keyed if agg[x] == t and x != t]
        said = _and(f"{o['table']} ({'domain ' + o['domain'] if o['domain'] else 'in no domain'})" for o in options)
        unassigned += [{"table": x, "reason": f"between {said}: its key {'+'.join(key_of[t])} holds a reference to each, and no "
                        "rule says which it belongs with" if x == t else f"kept with {t}, which waits for your answer"} for x in [t] + with_it]
        questions.append({"table": t, "question": f"Which does {t} belong with: {' or '.join(o['table'] for o in options)}?",
                          "options": options, **({"with_it": with_it} if with_it else {}),
                          "answer": f"Give your own cut in `domains`, with {t} in the domain you choose."})
    return {"domains": domains, "unassigned": sorted(unassigned, key=lambda u: u["table"].lower()), "interfaces": interfaces,
            **({"questions": questions} if questions else {}),
            "method": {"algorithm": "Leiden-style community detection (local moving, connected refinement, aggregation), "
                                    "deterministic: name order, no random seed",
                       "resolution": gamma, "min_tables": MIN_TABLES, "weights": {**WEIGHTS, **{f"extended {k}": v for k, v in EXTENDED_WEIGHTS.items()}},
                       "validated": validation is not None}}


def _plan_data(p) -> tuple[list[dict], list[dict]]:
    tables = [{"name": t.name, "key": p.keys.get(t.name, ([], ""))[0]} for t in p.schema]
    rels = [{"source": r.source, "source_cols": r.source_cols, "target": r.target, "target_cols": r.target_cols, "rule": r.rule}
            for r in p.relationships]
    rels += [{"source": r.source, "source_cols": r.source_cols, "target": r.target, "target_cols": r.target_cols,
              "rule": r.rule, "kind": r.kind, "extended": True} for r in getattr(p, "extended", [])]
    return tables, rels


def _plan_areas(p) -> dict[str, str]:
    """The areas of the pack tables the plan recognised (plan.pack, written by infer._pack), when the pack names them."""
    pack = getattr(p, "pack", None)
    if not pack or not pack.get("tables"):
        return {}
    from . import packs_together, sap_pack
    out = {}
    for name, tables in packs_together.every(pack):
        known = sap_pack.load(name)["tables"]
        out.update({t: known[n]["area"] for t, n in tables.items() if n in known and known[n].get("area")})
    return out


def propose_plan(p, validation: dict | None = None, gamma: float = RESOLUTION, areas: dict[str, str] | None = None) -> dict:
    """Domains of a plan (infer.plan). The names come from the plan's pack when it names its tables' areas; `areas`
    overrides that (pack_areas of a match the engine did not make itself)."""
    tables, rels = _plan_data(p)
    return propose(tables, rels, validation, gamma, areas if areas is not None else _plan_areas(p), getattr(p, "label", None))


def data_products(p) -> dict:
    """ED2 (the founder's editor test of 21 November 2026: the dry run's "Domains Krusgraph proposes", its "Data products"
    section and the site's demo grouped the shop's tables three ways). The one grouping of a plan's tables into data
    products that the editor's suggestions, the dry run's and the result's data product, and the site's demo all show:
    propose_plan on the plan the review left, by its rules only. The row check does not move a table between products
    (it only adds its verdict to the evidence), so checking the rows again never regroups them; a link rejected in the
    review does, since the plan no longer has it."""
    return propose_plan(p)


def propose_from_check(result: dict, gamma: float = RESOLUTION) -> dict:
    """Domains from browser_check.analyze's result, for /check's engine in the browser (its tables and relationships)."""
    return propose(result.get("tables", []), result.get("relationships", []), None, gamma)


# ------------------------------------------------------------------ ODCS contracts --------------------------------

def _logical(data_type: str) -> str:
    t = (data_type or "").lower()
    if any(w in t for w in ("int", "long", "short", "byte")):
        return "integer"
    if any(w in t for w in ("decimal", "numeric", "float", "double", "real", "money")):
        return "number"
    if "bool" in t or t == "bit":
        return "boolean"
    if "timestamp" in t or "datetime" in t:
        return "timestamp"
    if t == "date":
        return "date"
    return "string"


def _q(v) -> str:
    """A YAML scalar: plain when safe, otherwise double-quoted."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.\-/ ]*", s) and s.strip() == s and s.lower() not in ("true", "false", "null", "yes", "no", "on", "off", "y", "n"):
        return s
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _yaml(v, indent: int = 0) -> list[str]:
    pad = "  " * indent
    out: list[str] = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(x, (dict, list)) and x:
                out.append(f"{pad}{k}:")
                out += _yaml(x, indent + 1)
            else:
                out.append(f"{pad}{k}: {_q(x) if not isinstance(x, (dict, list)) else ('{}' if isinstance(x, dict) else '[]')}")
    else:
        for x in v:
            if isinstance(x, dict):
                lines = _yaml(x, indent + 1)
                out.append(f"{pad}- " + lines[0].lstrip())
                out += lines[1:]
            else:
                out.append(f"{pad}- {_q(x)}")
    return out


def _quote(name: str) -> str:
    return "[" + name.replace("]", "]]") + "]"


def contract(p, domain: dict, interfaces: list[dict], schema: str, source: str = "", validation: dict | None = None,
             extra=None, about: dict | None = None, of_domain: str | None = None) -> str:
    """One domain as an ODCS v3.2.0 data contract in YAML: each table with its columns and key, uniqueness of the key
    (duplicateValues mustBe 0), relationships as foreignKey, and an SQL rule counting orphans per relationship
    (mustBe 0). Freshness is left as a commented slaProperties block: the latency is the data owner's to agree.
    DPROD1: `of_domain` makes it one suggested product's contract: `domain` is then the product, of_domain its domain."""
    checks_k = {k["table"]: k for k in (validation or {}).get("keys", [])}
    checks_r = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r for r in (validation or {}).get("relationships", [])}
    mine = set(domain["tables"])
    L = getattr(p, "label", None) or (lambda rule: rule)     # the pack's own name where a person reads the rule (n79)
    rels = [r for r in list(p.relationships) if r.source in mine]
    objects, dated = [], []
    for name in domain["tables"]:
        t = p.schema[name]
        key = p.keys.get(name, ([], ""))
        props = []
        for c in t.columns:
            if c.name not in t.column_names:
                continue
            prop = {"name": c.name, "physicalName": c.name, "logicalType": _logical(c.data_type), "physicalType": c.data_type}
            if c.name in key[0]:
                prop.update({"primaryKey": True, "primaryKeyPosition": key[0].index(c.name) + 1, "required": True})
            props.append(prop)
            if prop["logicalType"] in ("date", "timestamp"):
                dated.append(f"{name}.{c.name}")
        obj = {"name": name, "physicalName": f"{schema}.{name}", "physicalType": "table", "logicalType": "object",
               "description": domain["reasons"].get(name, "") + (f"; key by rule {L(key[1])}" if key[0] or not domain.get("given") else ""),
               "properties": props}
        quality = []
        if key[0]:
            rule = {"name": f"{name}_key_unique", "description": f"Key {'+'.join(key[0])} ({L(key[1])}) has no duplicates",
                    "dimension": "uniqueness", "type": "library", "metric": "duplicateValues", "mustBe": 0,
                    "arguments": {"properties": list(key[0])}}
            k = checks_k.get(name)
            if k:
                rule["customProperties"] = [{"property": "lastCheck", "value": f"validate_plan: {k['verdict']}"}]
            quality.append(rule)
        own = [r for r in rels if r.source == name]
        for r in own:
            on = " AND ".join(f"t.{_quote(b)} = s.{_quote(a)}" for a, b in zip(r.source_cols, r.target_cols))
            some = " OR ".join(f"s.{_quote(a)} IS NOT NULL" for a in r.source_cols)
            rule = {"name": f"{name}_{'_'.join(r.source_cols)}_no_orphans".lower(),
                    "description": f"Every {name}.{'+'.join(r.source_cols)} with a value finds a row in {r.target} ({L(r.rule)})",
                    "dimension": "consistency", "type": "sql",
                    "query": (f"SELECT COUNT(*) FROM {_quote(schema)}.{_quote(name)} s WHERE ({some}) AND NOT EXISTS "
                              f"(SELECT 1 FROM {_quote(schema)}.{_quote(r.target)} t WHERE {on})"),
                    "mustBe": 0}
            k = checks_r.get((r.source, tuple(c.lower() for c in r.source_cols), r.target))
            if k:
                rule["customProperties"] = [{"property": "lastCheck", "value": f"validate_plan: {k['verdict']}"}]
            quality.append(rule)
        if quality:
            obj["quality"] = quality
        if own:
            obj["relationships"] = [{"type": "foreignKey",
                                     "from": f"{name}.{r.source_cols[0]}" if len(r.source_cols) == 1 else [f"{name}.{c}" for c in r.source_cols],
                                     "to": f"{r.target}.{r.target_cols[0]}" if len(r.target_cols) == 1 else [f"{r.target}.{c}" for c in r.target_cols]}
                                    for r in own]
        objects.append(obj)
    provides = sorted({i["consumer"] for i in interfaces if i["provider"] == domain["slug"]})
    consumes = sorted({i["provider"] for i in interfaces if i["consumer"] == domain["slug"]})
    desc = {"purpose": f"{'Data' if domain.get('given') else 'Proposed data'} product for the {domain['name']} domain of {schema}"
                       + (f" in {source}" if source else "") + f": {domain['name_reason']}.",
            "usage": ("Draft written by Krusgraph from the plan's keys and relationships; review before agreeing it. "
                      + (f"Provides keys to: {', '.join(provides)}. " if provides else "")
                      + (f"Consumes keys of: {', '.join(consumes)}." if consumes else "")).strip()}
    if of_domain:
        desc["purpose"] = (f"Suggested data product {domain['name']} from {schema}" + (f" in {source}" if source else "")
                           + f": {domain['name_reason']}.")
    doc = {"apiVersion": ODCS_VERSION, "kind": "DataContract", "id": f"krusgraph-{_slug(source or schema)}-{_slug(schema)}-{domain['slug']}",
           "name": domain["name"], "version": "0.1.0", "status": "draft", "domain": of_domain or domain["name"],
           "dataProduct": domain["slug"], "description": desc, "schema": objects}
    # the amount that is not there (amounts.py): the measure a semantic model gets from quantity × price, as a custom
    # property of the contract, so the data product says how its order amount is computed and where the price comes from
    from . import amounts as _amounts
    oa = _amounts.order_amount_measures(p)             # the price may sit in another domain (products beside the orders): still named
    custom = [{"property": f"measure.{_slug(m['name'])}", "value": m["expression"],
               "description": f"{m['table']}.{m['column']} is a quantity and {m['table']} carries no amount; the price is {m['dimension']}.{m['price']} "
                              f"({m['table']}.{m['via']} → {m['dimension']}, {m['rule']}). {m['price_note']}"} for m in oa["measures"] if m["table"] in mine]
    custom += [{"property": f"amount.{_slug(x['line'])}", "value": ", ".join(x["amounts"]), "description": x["why"]} for x in oa["own_amounts"] if x["line"] in mine]
    custom += list(extra(domain)) if callable(extra) else list(extra or [])   # n73: the caller's notes (the total that doubles, counted in the rows)
    if custom:
        doc["customProperties"] = custom
    if about:                                          # DPO1: the owner's purpose, team, contact and stated refresh
        from . import product_about as _about
        doc = _about.odcs(doc, about)
    lines = [f"# ODCS {ODCS_VERSION} draft from Krusgraph's plan: review before use. Nothing was created in Fabric."]
    lines += _yaml(doc)
    if dated and not (about or {}).get("refresh"):
        lines += ["# Freshness: agree a latency with the data owner, then uncomment (no value is assumed here).",
                  "# slaProperties:", "#   - property: latency", "#     value: <agree>", "#     unit: d",
                  _one_line(f"#     element: {dated[0]}")]
    return "\n".join(lines) + "\n"


def draft(p, schema: str, source: str = "", validation: dict | None = None, gamma: float = RESOLUTION, extra=None,
          areas: dict[str, str] | None = None, cut: dict | None = None) -> dict:
    """The proposal plus one ODCS contract per domain: {"domains", "unassigned", "interfaces", "method", "contracts"}.
    `extra`: more top-level customProperties per contract, a list or a function of the domain (n73: /check's amount notes).
    `areas`: {table: area} from a knowledge pack (pack_areas), for the domains' names (n72).
    `cut`: FIX6, a person's own {domain: [tables]}, kept as given instead of a proposal (domain_cut.py)."""
    if cut is not None:
        from . import domain_cut
        out = domain_cut.read(p, cut, validation)
    else:
        out = propose_plan(p, validation, gamma, areas)
    out["contracts"] = {d["slug"]: contract(p, d, out["interfaces"], schema, source, validation, extra) for d in out["domains"] if d["tables"]}
    return out
