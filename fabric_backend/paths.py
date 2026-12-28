"""Join paths through the plan: the shortest chain of relationships between two tables, with the rule per step
and a ready T-SQL SELECT … JOIN … using quoted identifiers (or the SQL of another dialect, `dialect=`; see
fabric_backend/dialects.py). No data is read.

Round JPATH1 (measured in examples/graph_map_measure):
- Conditional links. A pack link that holds only for some rows (plan.extended: an address valid today, a document
  category in VBFA, a join on a unique non-key column) is walked too, marked `conditional` with its condition, and its
  filter is in the SQL's ON clause. Among equally short paths, unconditional ones come first; `safest` stays over the
  key joins of plan.relationships.
- Fan-out. A path that goes up a many-to-one step and then down a one-to-many step (VBPA -> KNA1 -> VBAK) joins a start
  row to every end row that shares the middle row, not to one row of its own; it says so (`fan_out`) and comes after
  the paths that do not. When a link the plan held back connects the two tables directly (a pack link listed as not
  applied, or a column that could point at more than one table), that link leads, marked `held_back` with its caveat,
  and the fan-out paths are named under `not_offered` without SQL.
- Ties. Equally short paths with different meanings are not ordered by a fixed list: `role` (words of the caller's
  question, such as "ship to" or "payer") ranks the paths whose columns, middle tables or pack role carry those words
  first; when nothing settles it, `choose` near the top of the answer says that the caller has to pick.
- compact=True (the MCP tools): `safest` refers to the first path when it is the same path, and `coverage` speaks of
  the two tables and the links on the listed paths only.
"""
from __future__ import annotations

from collections import deque

from .dialects import TSQL, Dialect
from .infer import ExtendedRelationship, Plan, Relationship, _ref_candidates, _norm, _stem, _words
from .prefixed_names import field as _tilde_field, in_schema

CANDIDATES = 50                        # equally short paths enumerated before they are ranked and cut to `limit`
CLIENT_COLUMNS = frozenset({"mandt", "client", "rclnt"})


def _edges(plan: Plan, conditional: bool = False) -> dict[str, list[tuple[str, Relationship, bool]]]:
    """table -> [(neighbour, relationship, forward)]; forward means neighbour is the relationship's target. With
    `conditional`, plan.extended's links too (JPATH1)."""
    adj: dict[str, list] = {t.name: [] for t in plan.schema}
    rels = list(plan.relationships) + (list(getattr(plan, "extended", None) or []) if conditional else [])
    for r in rels:
        if r.source in adj and r.target in adj:
            adj[r.source].append((r.target, r, True))
            adj[r.target].append((r.source, r, False))
    return adj


def _shortest(plan: Plan, start: str, end: str, limit: int, conditional: bool) -> list[list[tuple[Relationship, bool]]]:
    adj = _edges(plan, conditional)
    dist = {start: 0}
    order = deque([start])
    while order:
        x = order.popleft()
        for y, _, _ in adj[x]:
            if y not in dist:
                dist[y] = dist[x] + 1
                order.append(y)
    if end not in dist:
        return []
    out: list[list[tuple[Relationship, bool]]] = []

    def walk(node: str, steps: list) -> None:
        if len(out) >= limit:
            return
        if node == end:
            out.append(list(steps))
            return
        for y, r, fwd in sorted(adj[node], key=lambda e: (e[0], e[1].rule, e[1].source_cols)):
            if dist.get(y) == dist[node] + 1:
                steps.append((r, fwd))
                walk(y, steps)
                steps.pop()
    walk(start, [])
    return out


def shortest_paths(plan: Plan, start: str, end: str, limit: int = 5) -> list[list[tuple[Relationship, bool]]]:
    """Every shortest path (up to `limit`) over plan.relationships as a list of (relationship, forward) steps; [] when
    none. The builders (data agent, demo, changes) read key joins only, so conditional links are not walked here."""
    return _shortest(plan, start, end, limit, conditional=False)


def is_conditional(r: Relationship) -> bool:
    return isinstance(r, ExtendedRelationship)


def _extra_on(r: Relationship, source_alias: str, target_alias: str, quote) -> list[str]:
    """The conditions of a conditional link besides its column equalities: the validity period and the row filters."""
    if not is_conditional(r):
        return []
    out = [r.period_sql(source_alias, target_alias, quote)] if r.kind == "valid_on" and r.valid_on else []
    return out + r.filter_sql("source", source_alias, quote) + r.filter_sql("target", target_alias, quote)


def condition_text(r: Relationship) -> str:
    """What a conditional link holds for, in the pack's own words (its note without the pack name and the sources)."""
    note = (getattr(r, "note", "") or "").strip()
    if "): " in note:
        note = note.split("): ", 1)[1]
    note = note.rsplit("; source: ", 1)[0].strip()
    if note:
        return note
    if getattr(r, "kind", "") == "unique":
        return f"joins on a unique column set of {r.target} that is not its key"
    return "holds only for the rows its filter keeps"


def sql_for(plan: Plan, start: str, path: list[tuple[Relationship, bool]], top: int = 100, dialect: Dialect = TSQL,
            leave_out: set[tuple[str, str]] | None = None, quiet: set[tuple[str, str]] = frozenset()) -> str:
    """SELECT … JOIN … along `path`: the start's key and the end's columns, without the (table, column) pairs in
    `leave_out` (the end's key stands in when nothing else is left). A conditional link's condition is in its ON. A key
    column in `quiet` (privacy.quiet_keys) is joined on and not output."""
    schema = plan.schema.schema
    qi = dialect.quote
    alias = {start: "t0"}
    tables = [start]
    joins = []
    for i, (r, fwd) in enumerate(path, 1):
        prev = tables[-1]
        nxt = r.target if fwd else r.source
        alias[nxt] = f"t{i}"
        tables.append(nxt)
        left_cols, right_cols = (r.source_cols, r.target_cols) if fwd else (r.target_cols, r.source_cols)
        on = [f"{alias[prev]}.{qi(a)} = {alias[nxt]}.{qi(b)}" for a, b in zip(left_cols, right_cols)]
        on += _extra_on(r, alias[prev] if fwd else alias[nxt], alias[nxt] if fwd else alias[prev], qi)
        joins.append(f"JOIN {dialect.table(schema, nxt)} AS {alias[nxt]} ON {' AND '.join(on)}")
    end = tables[-1]
    start_key = plan.keys.get(start, ([plan.schema[start].column_names[0]], ""))[0]
    safe = lambda t, c: in_schema(plan.schema, t, c)            # noqa: E731  TB3: VBAK~VBELN is output as VBELN
    select = [f"t0.{qi(c)} AS {qi(f'{start}_{safe(start, c)}')}" for c in start_key if (start, c) not in quiet]
    leave_out = leave_out or set()
    end_cols = [c for c in plan.schema[end].column_names if (end, c) not in leave_out] or (
        [c for c in plan.keys.get(end, ([], ""))[0] if (end, c) not in quiet])
    select += [f"{alias[end]}.{qi(c)}" + (f" AS {qi(safe(end, c))}" if safe(end, c) != c else "") for c in end_cols]
    return dialect.select(", ".join(select), f"\nFROM {dialect.table(schema, start)} AS t0\n" + "\n".join(joins), top)


def _components(plan: Plan, conditional: bool = False) -> dict[str, int]:
    adj = _edges(plan, conditional)
    comp: dict[str, int] = {}
    for i, t in enumerate(sorted(adj)):
        if t in comp:
            continue
        comp[t] = i
        stack = [t]
        while stack:
            x = stack.pop()
            for y, _, _ in adj[x]:
                if y not in comp:
                    comp[y] = i
                    stack.append(y)
    return comp


def missing_link_suggestions(plan: Plan, start: str, end: str, limit: int = 5) -> list[dict]:
    """When no path exists: columns on the start side that look like references (a reference suffix, not in any
    relationship) paired with single-key tables on the end side of the same data type, ranked by shared name words."""
    comp = _components(plan, conditional=True)
    side_a = {t for t, c in comp.items() if c == comp[start]}
    side_b = {t for t, c in comp.items() if c == comp[end]}
    linked = {(r.source, c.lower()) for r in list(plan.relationships) + list(getattr(plan, "extended", None) or [])
              for c in r.source_cols}
    types = {(t.name, c.name): (c.data_type or "").lower().split("(")[0] for t in plan.schema for c in t.columns}
    out = []
    for a_side, b_side in ((side_a, side_b), (side_b, side_a)):
        for ta in sorted(a_side):
            for c in plan.schema[ta].column_names:
                stem, suf = _stem(c)
                if not suf or (ta, c.lower()) in linked or c in plan.keys.get(ta, ([], ""))[0]:
                    continue
                for tb in sorted(b_side):
                    key = plan.keys.get(tb, ([], ""))[0]
                    if len(key) != 1 or types.get((tb, key[0])) != types.get((ta, c)):
                        continue
                    words = set(stem) | set(_words(c))
                    score = len(words & set(_words(tb))) + (2 if _norm(c) in _ref_candidates(tb) else 0)
                    out.append({"score": score, "strength": "name and type" if score else "type only",
                                "source": ta, "source_cols": [c], "target": tb, "target_cols": [key[0]],
                                "why": f"{ta}.{c} looks like a reference ({c!r} ends in {suf!r}), is in no relationship, and has the "
                                       f"same type as {tb}.{key[0]}" + ("; the names share a word" if score else "")})
    out.sort(key=lambda s: (-s["score"], s["source"], s["source_cols"], s["target"]))
    for s in out:
        s["confirmed"] = {"source": s["source"], "source_cols": s["source_cols"], "target": s["target"], "target_cols": s["target_cols"]}
    return out[:limit]


# ------------------------------------------------------------------ roles (JPATH1) -----------------------------------

def _pack_roles(plan: Plan) -> dict[tuple, str]:
    """{(source, target, non-client source columns upper): role} for the pack links that declare a role (VBRK.KUNRG ->
    KNA1: payer). Empty without a pack, or when the pack cannot be read."""
    pack = getattr(plan, "pack", None) or {}
    if not isinstance(pack, dict) or not isinstance(pack.get("tables"), dict) or not pack.get("pack"):
        return {}
    try:
        from . import sap_pack
        spec = sap_pack.load(pack["pack"])
    except Exception:                                                  # noqa: BLE001 - a role is a hint, never an error
        return {}
    by_pack: dict[str, list[str]] = {}
    for table, pack_table in pack["tables"].items():
        by_pack.setdefault(str(pack_table).upper(), []).append(table)
    out = {}
    for r in spec.get("relationships", []):
        if not r.get("role"):
            continue
        cols = tuple(c.upper() for c in r["source_cols"] if c.lower() not in CLIENT_COLUMNS)
        for s in by_pack.get(r["source"].upper(), []):
            for t in by_pack.get(r["target"].upper(), []):
                out.setdefault((s, t, cols), r["role"])
    return out


def _role_of(r: Relationship, roles: dict[tuple, str]) -> str:
    return roles.get((r.source, r.target, tuple(x.upper() for x in map(_tilde_field, r.source_cols) if x.lower() not in CLIENT_COLUMNS)), "")


def _same_word(a: str, b: str) -> bool:
    """ship ~ shipped, order ~ orders ~ ordered: equal, or a shared beginning of four letters or more that is at most
    two letters short of the shorter word."""
    if a == b:
        return True
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 4 and n >= min(len(a), len(b)) - 2


def _role_score(words: list[str], features: set[str]) -> tuple[int, list[str]]:
    hit = [w for w in words if any(_same_word(w, f) for f in features)]
    return len(hit), hit


def _features(tables: list[str], chain: list[tuple[Relationship, bool]], roles: dict[tuple, str]) -> set[str]:
    """The words that tell equally short paths apart: the referencing columns, the tables in the middle, the pack role."""
    out: set[str] = set()
    for t in tables[1:-1]:
        out.update(_words(t))
    for r, _fwd in chain:
        for c in r.source_cols:
            if _tilde_field(c).lower() not in CLIENT_COLUMNS:
                out.update(_words(_tilde_field(c)))
        out.update(_words(_role_of(r, roles)))
    return out - {"id", "key", "no", "nr"}


# ------------------------------------------------------------------ one path ---------------------------------------

def _steps(plan: Plan, start: str, p: list[tuple[Relationship, bool]], verified: set, roles: dict | None = None) -> list[dict]:
    from .graphs import certainty
    steps, node = [], start
    for r, fwd in p:
        nxt = r.target if fwd else r.source
        w = certainty(r, verified)
        st = {"from": node, "to": nxt, "on": [f"{a} = {b}" for a, b in zip(r.source_cols, r.target_cols)] if fwd
              else [f"{b} = {a}" for a, b in zip(r.source_cols, r.target_cols)],
              "rule": r.rule, "certainty": w, "cost": round(1 / w, 4), "direction": "many-to-one" if fwd else "one-to-many"}
        role = _role_of(r, roles or {})
        if role:
            st["role"] = role
        if is_conditional(r):                                           # JPATH1: walked, and said
            st["conditional"] = condition_text(r)
            extra = _extra_on(r, r.source, r.target, lambda c: c)
            if extra:
                st["and"] = extra
        if getattr(r, "_held_back", ""):
            st["held_back"] = r._held_back
        steps.append(st)
        node = nxt
    return steps


def fan_out(tables: list[str], steps: list[dict]) -> str:
    """The table where a path turns from many-to-one to one-to-many, or ''."""
    up = False
    for i, st in enumerate(steps):
        if st["direction"] == "many-to-one":
            up = True
        elif up:
            return tables[i]
    return ""


def _fan_out_why(start: str, end: str, pivot: str) -> str:
    return (f"goes up to {pivot} and down again: each {start} row is joined to every {end} row that shares its {pivot} "
            f"row, not to one row of its own, and totals can repeat")


def _path(plan: Plan, start: str, chain: list, verified: set, roles: dict, top: int, dialect: Dialect, mark) -> dict:
    steps = mark(_steps(plan, start, chain, verified, roles), chain)
    tables = [start] + [s["to"] for s in steps]
    out = {"tables": tables, "hops": len(steps), "steps": steps, "cost": round(sum(s["cost"] for s in steps), 4),
           "sql": sql_for(plan, start, chain, top, dialect)}
    if any("conditional" in s for s in steps):
        out["conditional"] = True                                       # the condition is on the step and in the SQL's ON
    pivot = fan_out(tables, steps)
    if pivot:
        out["fan_out"] = _fan_out_why(start, tables[-1], pivot)
    return out


def _reads(p: dict) -> str:
    """One path in a line, its columns and roles: sales_orders.ship_to_customer_id = customers.customer_id."""
    parts = []
    for st in p["steps"]:
        left = "+".join(o.split(" = ", 1)[0] for o in st["on"] if o.split(" = ", 1)[0].lower() not in CLIENT_COLUMNS)
        right = "+".join(o.split(" = ", 1)[1] for o in st["on"] if o.split(" = ", 1)[0].lower() not in CLIENT_COLUMNS)
        parts.append(f"{st['from']}.{left} = {st['to']}.{right}" + (f" ({st['role']})" if st.get("role") else "")
                     + (" [conditional]" if st.get("conditional") else "") + (" [held back]" if st.get("held_back") else ""))
    return "; ".join(parts)


# ------------------------------------------------------------------ held back (JPATH1) -------------------------------

def _held_back(plan: Plan, start: str, end: str) -> list[Relationship]:
    """Direct links between the two tables that the plan held back: a pack link listed as not applied (with its
    columns), or a column that could point at more than one table, one of them the other end. Each carries its caveat
    in `_held_back`."""
    out = []
    for x in ((getattr(plan, "pack", None) or {}).get("not_applied") or []) if isinstance(getattr(plan, "pack", None), dict) else []:
        if {x.get("source"), x.get("target")} == {start, end} and x.get("source_cols") and x.get("target_cols"):
            r = Relationship(x["source"], list(x["source_cols"]), x["target"], list(x["target_cols"]), f"{x.get('rule') or 'SAP pack'}, held back")
            r._held_back = x.get("why") or x.get("condition") or "listed by the pack, not applied"
            out.append(r)
    for a in getattr(plan, "ambiguous", None) or []:
        t, c = a.get("table"), a.get("column")
        other = end if t == start else start if t == end else None
        key = plan.keys.get(other, ([], ""))[0] if other else []
        if other and other in (a.get("candidates") or []) and len(key) == 1:
            r = Relationship(t, [c], other, [key[0]], f"{a.get('rule') or 'name rule'}, held back")
            r._held_back = (f"{t}.{c} could point at {', '.join(a['candidates'])}; it was not applied. Confirm it "
                            f"(confirmed=[{{source: {t}, source_cols: [{c}], target: {other}, target_cols: [{key[0]}]}}]) if it is this one")
            out.append(r)
    return out


# ------------------------------------------------------------------ the answer -------------------------------------

def join_path(plan: Plan, start: str, end: str, limit: int = 5, top: int = 100, validation: dict | None = None,
              dialect: Dialect = TSQL, role: str | None = None, compact: bool = False) -> dict:
    names = {t.name.lower(): t.name for t in plan.schema}
    missing = [x for x in (start, end) if x.lower() not in names]
    if missing:
        from .infer import PlanInputError
        raise PlanInputError("tables: not in the schema: " + ", ".join(repr(m) for m in missing))
    start, end = names[start.lower()], names[end.lower()]
    if start == end:
        return {"start": start, "end": end, "paths": [], "note": "start and end are the same table"}
    from .graphs import _verified, counted_active_set, edges, safest_path
    verified = _verified(validation)
    # BL63: with validate_plan's counts, the safest path follows the semantic model's active set (BL51's counted rules)
    # where one connects the two tables, and every step says whether its relationship is active there. Without counts,
    # or with an answer that counted none of the links, the answer is exactly as before.
    by_counts = counted_active_set(plan, edges(plan, validation), validation) if validation else None
    active_ids = {id(e["rel"]) for e in by_counts[0]} if by_counts is not None else None
    why_off = {id(e["rel"]): e["why"] for e in by_counts[1]} if by_counts is not None else {}

    def mark(steps: list[dict], chain: list) -> list[dict]:
        if active_ids is None:
            return steps
        for st, (r, _fwd) in zip(steps, chain):
            st["active"] = id(r) in active_ids
            if id(r) in why_off:
                st["inactive_why"] = why_off[id(r)]
        return steps
    roles = _pack_roles(plan)
    words = [w for w in _words(role or "") if w not in ("the", "a", "an", "of", "its", "id")]
    chains = _shortest(plan, start, end, CANDIDATES, conditional=True)
    built = [(_path(plan, start, c, verified, roles, top, dialect, mark), c) for c in chains]
    scored = []
    for i, (p, c) in enumerate(built):
        n_cond = sum(1 for r, _ in c if is_conditional(r))
        score, hit = _role_score(words, _features(p["tables"], c, roles)) if words else (0, [])
        scored.append(((n_cond, -score, bool(p.get("fan_out")), i), p, c, hit))
    scored.sort(key=lambda x: x[0])
    out: dict = {"start": start, "end": end}

    held = _held_back(plan, start, end)
    not_offered = []
    if held and (not scored or all(p.get("fan_out") for _, p, _, _ in scored)):
        # JPATH1: every path over the plan's links fans out; the held-back link is the one that joins a row to its own
        not_offered = [{"tables": p["tables"], "why": p["fan_out"]} for _, p, _, _ in scored]
        scored = [((0, 0, False, i), _path(plan, start, [(r, r.source == start)], verified, roles, top, dialect, lambda s, _c: s),
                   [(r, r.source == start)], []) for i, r in enumerate(held)]
        for _, p, _, _ in scored:
            p["held_back"] = True                                       # the caveat is on the step
    scored = scored[:limit]
    paths = [p for _, p, _, _ in scored]
    head = scored[0][0][:3] if scored else None
    tied = [x for x in scored if x[0][:3] == head]
    if len(tied) > 1 and not not_offered:
        out["choose"] = {"line": (f"{len(tied)} equally short paths connect {start} and {end} with different meanings; their order "
                                  "here is by name, not by what you mean. Pick the one your question means"
                                  + (f" (role {role!r} did not tell them apart)" if words else
                                     ", or call again with role= naming it in your question's words (for example \"ship to\" or \"payer\")")
                                  + "."),
                         "paths": [f"{n}: {_reads(p)}" for n, (_, p, _, _) in enumerate(tied, 1)]}
    elif words and scored and len(scored) > 1 and scored[0][3]:
        out["role"] = (f"{role!r} matched path 1 by {', '.join(repr(w) for w in scored[0][3])}; the other equally short "
                       "paths are listed after it")
    out["paths"] = paths
    if not_offered:
        out["not_offered"] = not_offered
        out["held_back"] = (f"no relationship in the plan joins a {start} row to its own {end} row: the paths over the plan's "
                            "links fan out (see not_offered). The first path is a link the plan held back; its step says why "
                            "and which rows it holds for")

    safest = safest_path(plan, start, end, validation, only=active_ids) if active_ids is not None else None
    on_active = safest is not None
    if safest is None:
        safest = safest_path(plan, start, end, validation)
    if safest and not not_offered:
        chain = [(s["rel"], s["forward"]) for s in safest]
        out["safest"] = _path(plan, start, chain, verified, roles, top, dialect, mark)
        shortest_cost = min(p["cost"] for p in paths)
        if active_ids is not None:
            out["active_by_counts"] = on_active
            out["safest"]["why"] = (
                ("it goes over the relationships the semantic model keeps active by validate_plan's counts (BL51)"
                 + ("; it is also a shortest path" if out["safest"]["hops"] <= min(p["hops"] for p in paths) else
                    "; a shorter path uses a relationship the counts left inactive (see each step's inactive_why)"))
                if on_active else
                "no path over the relationships the counts keep active connects the two tables, so this one uses an inactive "
                "relationship (see each step's active and inactive_why); in the semantic model it needs USERELATIONSHIP")
        elif any("conditional" in p for p in paths) and all("conditional" in p for p in paths):
            out["safest"]["why"] = ("over the plan's key joins, without the conditional links the shorter paths above use "
                                    f"({out['safest']['hops']} hop(s) against {paths[0]['hops']})")
        elif out["safest"]["cost"] < shortest_cost - 1e-9:
            weakest = min((s for p in paths for s in p["steps"]), key=lambda s: s["certainty"])
            out["safest"]["why"] = (f"the shortest path uses a {weakest['rule']} link ({weakest['from']} -> {weakest['to']}, certainty "
                                    f"{weakest['certainty']}); the safest takes {out['safest']['hops']} hop(s) over links of certainty "
                                    f"{min(s['certainty'] for s in out['safest']['steps'])} or more (cost {out['safest']['cost']} against {shortest_cost})")
        else:
            out["safest"]["why"] = "the shortest path is also the safest"
    elif paths and "conditional" in paths[0] and not not_offered:
        out["safest"] = {"same_as": "paths[0]", "why": "no chain of key joins connects the two tables; the first path is conditional "
                                                         "and holds under its condition"}
    if not paths:
        out["note"] = f"no chain of relationships connects {start} and {end}"
        out["suggestions"] = missing_link_suggestions(plan, start, end)
        if not out["suggestions"]:
            out["note"] += "; no column on either side looks like a reference to the other, so a relationship would need to be given in `confirmed`"
    elif not_offered:
        pass
    elif "conditional" in paths[0]:
        out["note"] = ("the first path is conditional: it holds only for the rows its step's `conditional` names, and that "
                       "condition is in its SQL's ON clause")
    elif len(paths) > 1 and "choose" not in out:
        out["note"] = f"{len(paths)} paths of {paths[0]['hops']} hops are equally short; each is listed with its SQL"
    if compact:
        _compact(out, plan, validation)
    return out


def _same(a: dict, b: dict) -> bool:
    return a.get("tables") == b.get("tables") and [s["on"] for s in a.get("steps", [])] == [s["on"] for s in b.get("steps", [])]


def _compact(out: dict, plan: Plan, validation: dict | None) -> None:
    """For the MCP tools (JPATH1): `safest` refers to the first path when it is that path, and `coverage` speaks of the
    two tables and the links on the listed paths, not of the whole plan."""
    s = out.get("safest")
    if s and "same_as" not in s and out.get("paths") and _same(s, out["paths"][0]):
        out["safest"] = {"same_as": "paths[0]", "why": s.get("why", "")}
        if "active_by_counts" in out:
            out["safest"]["active_by_counts"] = out["active_by_counts"]
    out["coverage"] = pair_coverage(plan, out, validation)


def pair_coverage(plan: Plan, out: dict, validation: dict | None = None) -> dict:
    """The evidence behind this answer only: the two tables' keys and the links on the paths listed (and safest)."""
    from . import coverage as C
    st = C.states(plan, validation)
    start, end = out["start"], out["end"]
    keys = {t: st.get(C._key_id(t), "no key") for t in (start, end)}
    rels = {(r.source, r.target, tuple(c.lower() for c in r.source_cols)): r
            for r in list(plan.relationships) + list(getattr(plan, "extended", None) or [])}
    used: dict[str, str] = {}
    for p in list(out.get("paths") or []) + ([out["safest"]] if isinstance(out.get("safest"), dict) and "steps" in out["safest"] else []):
        for s in p["steps"]:
            if s.get("held_back"):
                used[f"{s['from']}->{s['to']} ({', '.join(s['on'])})"] = "held back, not applied"
                continue
            if s["direction"] == "many-to-one":
                src, tgt, cols = s["from"], s["to"], [o.split(" = ", 1)[0] for o in s["on"]]
            else:
                src, tgt, cols = s["to"], s["from"], [o.split(" = ", 1)[1] for o in s["on"]]
            r = rels.get((src, tgt, tuple(c.lower() for c in cols)))
            if r is not None:
                used[C._rel_id(r.source, r.source_cols, r.target)] = st.get(C._rel_id(r.source, r.source_cols, r.target), "")
    counts: dict[str, int] = {}
    for v in used.values():
        counts[v] = counts.get(v, 0) + 1
    head = "; ".join(f"{t}: key {v}" if v != "no key" else f"{t}: no key" for t, v in keys.items())
    if used:
        head += f"; {len(used)} link(s) on these paths: " + ", ".join(f"{n} {s}" for s, n in sorted(counts.items()))
    res = {"headline": head + ".", "links": used}
    if not validation:
        res["next"] = "validate_plan counts the keys and links against the rows"
    return res
