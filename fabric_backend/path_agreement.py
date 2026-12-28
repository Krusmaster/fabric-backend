"""Path agreement (round GRAPH2b): do two paths between the same two tables lead to the same row?

A plan can reach one table from another two ways. `orders.customer_id -> customers` and `orders.ship_to_id ->
addresses -> customers` both lead from an order to a customer; `sales.order_date_id` and `sales.ship_date_id` both lead
from a sale to a date. A semantic model keeps one path active and the other inactive. Whether the inactive one is a
shortcut (the same row either way) or a second meaning (a role) is a question about the rows, and this module counts it.

    pairs(plan)      the directed pairs of paths: many side to one side, at most MAX_HOPS links each, no table twice,
                     inner tables apart, at most MAX_TABLES tables in all, in a fixed order
    sql(...)         one counting statement per pair: five sums, no row returned
    outcome(...)     not_comparable / same / mostly_same / differs, by the fixed thresholds below
    check(...)       counts at most `limit` pairs within the call's time budget, each pair after its own checks

The count never changes which relationship is active: it is written next to the inactive one (graphs.analyze,
semantic_model.active_set) with what a person can do about it. docs/INFERENCE.md, "Two paths, same answer?", has the
mathematics and the shop example; tests/test_path_agreement.py recomputes that example.

Pure Python; reads no environment variable (server.py reads KRUSGRAPH_PATH_AGREEMENT). No row value is ever written
into a statement or an answer: only table and column names from the metadata, quoted as identifiers, and counts.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

from .dialects import TSQL, Dialect
from .dialects import of as dialect_of
from .prefixed_names import field as _tilde_field

MAX_HOPS = 3            # links on one path
MAX_TABLES = 4          # tables in one pair, the two ends included
MAX_PAIRS = 20          # pairs counted in one call (and never more than the call's max_items)
MOSTLY = 0.99           # agreement at or above this, below 1: mostly_same
FEW_ROWS = 300          # `same` on fewer compared rows than this carries few_rows (3/300 = 1 %, the rule of three)

OUTCOMES = ("not_comparable", "same", "mostly_same", "differs")
NOTE = ("Counts over the whole tables at the moment of the call. Two values that are equal but missing in the target "
        "count as the same; the relationship check counts those as orphans.")
BEYOND_LIMIT = "not counted: beyond the pairs one call counts (pass tables=[...] to count these)"
_NO_SUFFIX = ("MANDT", "RCLNT", "CLIENT")
_PARENT, _CHILD = {"parent", "from", "source", "upper"}, {"child", "to", "target", "lower", "component"}


@dataclass(frozen=True)
class Pair:
    source: str
    target: str
    first: tuple            # the shorter path: Relationship objects, source to target
    second: tuple

    @property
    def parallel(self) -> bool:
        return len(self.first) == 1 and len(self.second) == 1

    @property
    def joins(self) -> int:
        return len(self.first) - 1 + len(self.second) - 1

    @property
    def tables(self) -> set[str]:
        return {self.source, self.target} | _inner(self.first) | _inner(self.second)

    @property
    def id(self) -> str:
        return f"pair:{self.source}>{self.target}:{_path_id(self.first)}|{_path_id(self.second)}"

    def links(self):
        return list(self.first) + list(self.second)


def _cols(r) -> str:
    return "+".join(r.source_cols)


def _path_id(p) -> str:
    return _cols(p[0]) + "".join(f">{r.source}.{_cols(r)}" for r in p[1:])


def link_text(r) -> str:
    """`orders.customer_id -> customers`, as the model's README names a relationship."""
    return f"{r.source}.{_cols(r)} -> {r.target}"


def path_text(p) -> str:
    """`orders.ship_to_id -> addresses.customer_id -> customers`: the path as a person reads it."""
    return " -> ".join([f"{r.source}.{_cols(r)}" for r in p] + [p[-1].target])


def _chain(texts: list[str]) -> str:
    """path_text from an answer's link texts (`orders.ship_to_id -> addresses (R5)`, ...)."""
    links = [x.rsplit(" (", 1)[0] for x in texts]
    return " -> ".join([x.split(" -> ")[0] for x in links] + [links[-1].split(" -> ")[1]])


def _inner(p) -> set[str]:
    return {r.target for r in p[:-1]}


def _key(r) -> tuple:
    return r.key


def directed_paths(out: dict, a: str, max_hops: int = MAX_HOPS) -> list[tuple]:
    """Every path from `a` that follows links from the many side to the one side, 1 to max_hops links, no table
    visited twice. Depth first, links in a fixed order, so the same plan gives the same list."""
    found: list[tuple] = []

    def walk(path: tuple, seen: set[str]) -> None:
        here = path[-1].target if path else a
        if len(path) >= max_hops:
            return
        for r in out.get(here, []):
            if r.target in seen:
                continue
            p = path + (r,)
            found.append(p)
            walk(p, seen | {r.target})

    walk((), {a})
    return found


def _usable(r) -> bool:
    from .paths import is_conditional
    return r.source != r.target and not is_conditional(r) and bool(r.source_cols) and len(r.source_cols) == len(r.target_cols)


def pairs(plan, inactive: frozenset | set = frozenset(), tables=None) -> list[Pair]:
    """The pairs of paths to count, in order: pairs with a link the active set left inactive first; then parallel
    links; then fewer joins; then pairs whose links are all declared or confirmed; then names. `inactive`: the
    Relationship.key of each inactive link. `tables`: only pairs whose tables are all in it."""
    from .graphs import DECLARED
    out: dict[str, list] = {}
    for r in plan.relationships:
        if _usable(r):
            out.setdefault(r.source, []).append(r)
    for links in out.values():
        links.sort(key=lambda r: (r.target, [c.lower() for c in r.source_cols]))
    keep = set(tables) if tables is not None else None
    found: list[Pair] = []
    for a in sorted(out):
        by_end: dict[str, list[tuple]] = {}
        for p in directed_paths(out, a, MAX_HOPS):
            by_end.setdefault(p[-1].target, []).append(p)
        for c, ps in sorted(by_end.items()):
            for p, q in combinations(ps, 2):
                ip, iq = _inner(p), _inner(q)
                if ip & iq or len({a, c} | ip | iq) > MAX_TABLES:
                    continue
                if keep is not None and not ({a, c} | ip | iq) <= keep:
                    continue
                f, s = sorted((p, q), key=lambda x: (len(x), _path_id(x)))
                found.append(Pair(a, c, f, s))

    def touches(x: Pair) -> bool:
        return any(_key(r) in inactive for r in x.links())

    def declared(x: Pair) -> bool:
        return all(r.rule in DECLARED for r in x.links())

    return sorted(found, key=lambda x: (not touches(x), not x.parallel, x.joins, not declared(x),
                                        x.source, x.target, _path_id(x.first), _path_id(x.second)))


# ------------------------------------------------------------------ SQL ----------------------------------------------

def _end(pair_path, prefix: str, schema: str, dialect: Dialect) -> tuple[list[str], dict[str, str], str]:
    """(LEFT JOINs, target key column -> the expression that holds this path's end value, has-a-value condition)."""
    from .evidence import initial_sql
    from .sap_pack import BLANK_RULES, initial_columns
    q = dialect.quote
    joins, cur = [], "s"
    for i, r in enumerate(pair_path[:-1], 1):
        alias = f"{prefix}{i}"
        on = " AND ".join(f"{cur}.{q(a)} = {alias}.{q(b)}" for a, b in zip(r.source_cols, r.target_cols))
        joins.append(f"LEFT JOIN {dialect.table(schema, r.target)} AS {alias} ON {on}")
        cur = alias
    last = pair_path[-1]
    ends = {str(b).lower(): f"{cur}.{q(a)}" for a, b in zip(last.source_cols, last.target_cols)}
    has = " AND ".join(f"{cur}.{q(a)} IS NOT NULL" for a in last.source_cols)
    if last.rule in BLANK_RULES:                                   # SAP's blank reference is no reference
        has += "".join(f" AND LTRIM(RTRIM({cur}.{q(a)})) <> ''" for a in last.source_cols if _tilde_field(a).upper() not in _NO_SUFFIX)
    if last.rule == "SAP pack":
        has += initial_sql(initial_columns(last.source, last.source_cols, last.target), cur, q)
    return joins, ends, f"({has})"


def _sums(pair: Pair, schema: str, dialect: Dialect, n: str = "") -> tuple[list[str], list[str]]:
    jp, ep, hp = _end(pair.first, "p", schema, dialect)
    jq, eq, hq = _end(pair.second, "q", schema, dialect)
    equal = " AND ".join(f"{ep[k]} = {eq[k]}" for k in sorted(ep))
    cols = [f"SUM(CASE WHEN {hp} AND {hq} THEN 1 ELSE 0 END) AS compared{n}",
            f"SUM(CASE WHEN {hp} AND {hq} AND ({equal}) THEN 1 ELSE 0 END) AS same{n}",
            f"SUM(CASE WHEN {hp} AND NOT {hq} THEN 1 ELSE 0 END) AS only_first{n}",
            f"SUM(CASE WHEN NOT {hp} AND {hq} THEN 1 ELSE 0 END) AS only_second{n}"]
    return cols, jp + jq


def sql(schema: str, pair: Pair, dialect: Dialect = TSQL) -> str:
    """One statement for one pair: rows_read, compared, same, only_first, only_second. The source table is `s`; the
    inner tables of `first` are p1, p2, those of `second` q1, q2, each joined with LEFT JOIN on the link's columns. A
    path's end value is its last link's columns read in its last table, so the last hop needs no join (the target's key
    is unique, so equal values are the same row)."""
    cols, joins = _sums(pair, schema, dialect)
    return (f"SELECT {dialect.count}(*) AS rows_read, " + ", ".join(cols)
            + f" FROM {dialect.table(schema, pair.source)} AS s" + "".join(f" {j}" for j in joins))


def combined_sql(schema: str, source: str, group: list[Pair], dialect: Dialect = TSQL) -> str:
    """The parallel pairs of one source table in one statement (no join, one read): the sums of pair i end in _i."""
    cols: list[str] = []
    for i, pair in enumerate(group, 1):
        cols += _sums(pair, schema, dialect, f"_{i}")[0]
    return f"SELECT {dialect.count}(*) AS rows_read, " + ", ".join(cols) + f" FROM {dialect.table(schema, source)} AS s"


# ------------------------------------------------------------------ outcome and words ---------------------------------

def outcome(compared: int, same: int) -> str:
    if compared <= 0:
        return "not_comparable"
    if same == compared:
        return "same"
    return "mostly_same" if same / compared >= MOSTLY else "differs"


def _role(pair: Pair, inactive: set) -> str:
    from .infer import _role as role_of
    for r in [r for r in pair.links() if _key(r) in inactive] + list(pair.second) + list(pair.first):
        name = role_of(r)
        if name:
            return name
    r = next((r for r in pair.links() if _key(r) in inactive), pair.second[0])
    return "_".join(c.lower() for c in r.source_cols)


def _edge_note(pair: Pair) -> str | None:
    """A parallel pair whose two columns read as the two ends of one edge (parent_item_id / child_item_id)."""
    if not pair.parallel:
        return None
    from .infer import _words
    a = set(_words(pair.first[0].source_cols[0]))
    b = set(_words(pair.second[0].source_cols[0]))
    if (a & _PARENT and b & _CHILD) or (a & _CHILD and b & _PARENT):
        return ("the two columns look like the two ends of a parent-child edge (an edge list), not two roles; "
                "edge lists are not handled by this count")
    return None


def _reads(pair: Pair, n: dict, out: str) -> str:
    a, c = pair.source, pair.target
    if out == "not_comparable":
        return f"No row of {a} has a value on both paths, so nothing could be compared."
    head = f"On {n['same']} of {n['compared']} rows with a value on both paths, {a} reaches the same {c} row either way."
    if out == "same":
        tail = " Fewer than 300 rows were compared." if n["compared"] < FEW_ROWS else ""
    else:
        tail = f" {n['compared'] - n['same']} rows reach a different {c} row."
    cover = ""
    if n["only_first"]:
        cover += f" {n['only_first']} rows reach {c} only through {path_text(pair.first)}."
    if n["only_second"]:
        cover += f" {n['only_second']} rows reach {c} only through {path_text(pair.second)}."
    return head + tail + cover


def _confirm(links) -> str:
    return "[" + ", ".join(f"{{source: {r.source}, source_cols: [{', '.join(r.source_cols)}], target: {r.target}}}" for r in links) + "]"


def _next(pair: Pair, out: str, inactive: set, role: str) -> str:
    from .graphs import DECLARED
    gone = [r for r in pair.links() if _key(r) in inactive]
    if out == "same":
        if not gone:
            return "Both paths are active in the model as planned; nothing to decide here."
        if pair.parallel:
            return "The two links lead to the same row on every compared row; the inactive one adds nothing today."
        if any(r in pair.first for r in gone):
            return ("The inactive link is a shortcut of the longer path on every compared row; the model needs no "
                    "USERELATIONSHIP for it.")
        todo = [r for r in pair.second if r.rule not in DECLARED]
        return ("Nothing changes on its own. To make " + path_text(pair.second) + " active instead, pass confirmed="
                + _confirm(todo) + "; confirmed links rank first in the active set.")
    if out == "mostly_same":
        return ("Look at the rows that differ (sample_rows on " + pair.source + "); they are likely a data error, or the "
                "inactive link has a second meaning on a few rows. Record the decision in review_plan.")
    if out == "differs":
        return (f"The inactive link carries its own meaning (role {role}): use it in a measure with USERELATIONSHIP, or "
                "give the role its own dimension table; semantic_model_draft writes both ways in its README.")
    return "Nothing to compare: fill the columns, or leave the pair as it is."


def _result(pair: Pair, row: dict, sql_text: str, inactive: set, suffix: str = "") -> dict:
    n = {k: int(row.get(f"{k}{suffix}") or 0) for k in ("compared", "same", "only_first", "only_second")}
    rows = int(row.get("rows_read") or 0)
    out = outcome(n["compared"], n["same"])
    role = _role(pair, inactive) if out == "differs" else ""
    entry = {"id": pair.id, "from": pair.source, "to": pair.target,
             "first": [f"{link_text(r)} ({r.rule})" for r in pair.first],
             "second": [f"{link_text(r)} ({r.rule})" for r in pair.second],
             "rows": rows, "compared": n["compared"], "same": n["same"], "differs": n["compared"] - n["same"],
             "only_first": n["only_first"], "only_second": n["only_second"]}
    if n["compared"]:
        entry["agreement"] = round(n["same"] / n["compared"], 4)
    entry["outcome"] = out
    if out == "same" and n["compared"] < FEW_ROWS:
        entry["few_rows"] = True
    if role:
        entry["role"] = role
    entry["inactive"] = [link_text(r) for r in pair.links() if _key(r) in inactive]
    if (note := _edge_note(pair)):
        entry["edge_note"] = note
    entry["reads"] = _reads(pair, n, out)
    entry["next"] = _next(pair, out, inactive, role)
    entry["sql"] = sql_text
    return entry


# ------------------------------------------------------------------ the count ----------------------------------------

def _types(plan, table: str) -> dict[str, str]:
    try:
        return {c.name.lower(): c.data_type for c in plan.schema[table].columns}
    except Exception:                                                # noqa: BLE001 - a table the metadata lacks
        return {}


def blocked(plan, pair: Pair, keys: list[dict]) -> str | None:
    """Why a pair cannot be counted safely, or None. A join onto an inner table needs that table's key counted unique
    with no NULL in this call (else a join can repeat rows); the two end values need types of the same kind; the two
    paths must end on the same key columns of the target."""
    from .evidence import target_key_unique
    from .infer import _tn_family
    for r in pair.links():
        if r.target != pair.target and not target_key_unique(keys, r.target, r.target_cols):
            return (f"not counted: the key of {r.target} was not counted unique in this call; count it first "
                    f"(validate_plan with tables=[{', '.join(sorted(pair.tables))}])")
    a, b = pair.first[-1], pair.second[-1]
    if sorted(c.lower() for c in a.target_cols) != sorted(c.lower() for c in b.target_cols):
        return f"not counted: the two paths end on different columns of {pair.target}"
    ta, tb = _types(plan, a.source), _types(plan, b.source)
    by_a = {str(t).lower(): _tn_family(ta.get(str(s).lower())) for s, t in zip(a.source_cols, a.target_cols)}
    by_b = {str(t).lower(): _tn_family(tb.get(str(s).lower())) for s, t in zip(b.source_cols, b.target_cols)}
    if any(by_a[k] != by_b.get(k) for k in by_a):
        return "not counted: the two end columns have different types"
    return None


def inactive_keys(plan, validation: dict | None) -> set:
    """Relationship.key of every link the active set leaves inactive, as analyze_schema and the model choose it."""
    from . import graphs
    es = graphs.edges(plan, validation)
    counted = graphs.counted_active_set(plan, es, validation)
    _, inactive = counted if counted is not None else graphs.spanning_forest(plan, es)
    return {e["rel"].key for e in inactive}


def check(plan, execute, validation: dict, tables=None, limit: int = MAX_PAIRS) -> dict:
    """Count at most `limit` pairs (MAX_PAIRS by default; the server passes min(MAX_PAIRS, max_items)). Before every
    statement the call's time budget is looked at; a failed statement makes its pair "not counted: <reason>", and after
    evidence.STOP_AFTER_FAILURES failures in a row with the same error the rest is not tried."""
    from . import budget as _budget
    from .evidence import STOP_AFTER_FAILURES, failed_reason
    schema = plan.schema.schema
    dialect = dialect_of(execute)
    inactive = inactive_keys(plan, validation)
    todo = pairs(plan, inactive, tables)
    limit = max(0, min(int(limit), MAX_PAIRS))
    keys = list(validation.get("keys") or [])
    done: dict[str, dict] = {}
    not_counted: dict[str, str] = {}
    fails = {"row": 0, "last": None, "stopped": None}

    def failed(ids: list[str], e: BaseException) -> None:
        reason = failed_reason(e)
        for i in ids:
            not_counted[i] = reason
        if reason == _budget.NOT_CHECKED:
            return
        kind = type(e).__name__
        fails["row"] = fails["row"] + 1 if fails["last"] == kind else 1
        fails["last"] = kind
        if fails["row"] >= STOP_AFTER_FAILURES:
            fails["stopped"] = (f"not counted: {STOP_AFTER_FAILURES} counting queries in a row failed ({kind}); "
                                "the rest was not tried")

    def stop(pair_id: str) -> bool:
        if _budget.expired():
            not_counted[pair_id] = _budget.NOT_CHECKED
            return True
        if fails["stopped"]:
            not_counted[pair_id] = fails["stopped"]
            return True
        return False

    selected = todo[:limit]
    for pair in todo[limit:]:
        not_counted[pair.id] = BEYOND_LIMIT
    ready = []
    for pair in selected:
        why = blocked(plan, pair, keys)
        if why:
            not_counted[pair.id] = why
        else:
            ready.append(pair)
    groups: dict[str, list[Pair]] = {}
    for pair in ready:
        if pair.parallel:
            groups.setdefault(pair.source, []).append(pair)
    groups = {s: g for s, g in groups.items() if len(g) >= 2}
    ran: set[str] = set()

    def run_one(pair: Pair) -> None:
        if stop(pair.id):
            return
        text = sql(schema, pair, dialect)
        try:
            row = execute(text)[0]
        except Exception as e:                                      # noqa: BLE001 - this pair, not the call
            failed([pair.id], e)
            return
        fails["row"], fails["last"] = 0, None
        done[pair.id] = _result(pair, row, text, inactive)

    def run_group(source: str) -> None:
        ran.add(source)
        group = groups[source]
        if stop(group[0].id):
            not_counted.pop(group[0].id, None)                      # each is looked at again on its own
            return
        text = combined_sql(schema, source, group, dialect)
        try:
            row = execute(text)[0]
            for i in range(1, len(group) + 1):
                if f"compared_{i}" not in row:
                    raise LookupError(f"no compared_{i} in the answer")
        except Exception as e:                                      # noqa: BLE001 - each pair on its own instead
            if isinstance(e, _budget.TimeUp) or _budget.expired():
                failed([p.id for p in group], e)
            return
        fails["row"], fails["last"] = 0, None
        for i, pair in enumerate(group, 1):
            done[pair.id] = _result(pair, row, text, inactive, suffix=f"_{i}")

    for pair in ready:
        if pair.id in done or pair.id in not_counted:
            continue
        if pair.source in groups and pair.source not in ran:
            run_group(pair.source)
            if pair.id in done or pair.id in not_counted:
                continue
        run_one(pair)

    counted = [done[p.id] for p in todo if p.id in done]
    left = [{"id": p.id, "evidence": not_counted[p.id]} for p in todo if p.id in not_counted]
    by = {o: sum(1 for x in counted if x["outcome"] == o) for o in OUTCOMES}
    summary = (f"{len(counted)} pair{'s' if len(counted) != 1 else ''} of paths counted: {by['same']} same, "
               f"{by['mostly_same']} mostly same, {by['differs']} differs"
               + (f", {by['not_comparable']} not comparable" if by["not_comparable"] else "")
               + f"; {len(left)} not counted")
    return {"summary": summary, "pairs": counted, "not_counted": left,
            "limits": {"pairs_found": len(todo), "max_pairs": limit, "max_hops": MAX_HOPS, "max_tables": MAX_TABLES},
            "note": NOTE}


def plain_same(entry: dict) -> bool:
    """A `same` pair with nothing to add: full coverage both ways and enough rows. The summary form counts these."""
    return (entry.get("outcome") == "same" and not entry.get("few_rows") and not entry.get("only_first")
            and not entry.get("only_second"))


def digest(full: dict) -> dict:
    """validate_plan's summary form: every pair that is not a plain `same` (without its SQL), plain ones as a count."""
    shown = [{k: v for k, v in e.items() if k != "sql"} for e in full.get("pairs", []) if not plain_same(e)]
    out = {"summary": full.get("summary", ""), "pairs": shown,
           "same_left_out": sum(1 for e in full.get("pairs", []) if plain_same(e))}
    for k in ("not_counted", "limits", "note"):
        if k in full:
            out[k] = full[k]
    return out


# ------------------------------------------------------------------ the words next to an inactive link ----------------

def sentence(entry: dict, link: str) -> str | None:
    """The words added to an inactive link's reason, or None (not comparable). `link` is link_text of the link."""
    out = entry.get("outcome")
    mine_first = any(x.startswith(link + " (") for x in entry.get("first", []))
    other = entry["second"] if mine_first else entry["first"]
    other_text = _chain(other)
    mine_only = entry.get("only_first" if mine_first else "only_second", 0)
    if out == "same":
        s = (f"path agreement: the same {entry['to']} row as {other_text} on {entry['same']} of {entry['compared']} rows "
             "with a value on both")
        if entry.get("few_rows"):
            s += " (fewer than 300 rows compared)"
        if mine_only:
            s += f"; {mine_only} rows reach {entry['to']} only through this link"
        return s
    if out == "mostly_same":
        return (f"path agreement: {entry['same']} of {entry['compared']} rows agree with {other_text}, {entry['differs']} "
                "differ; likely a data error or a second meaning")
    if out == "differs":
        return (f"path agreement: a second meaning ({entry['differs']} of {entry['compared']} rows differ from "
                f"{other_text}); role {entry.get('role', '')}")
    return None


def by_link(agreement: dict | None) -> dict[str, list[dict]]:
    """link_text -> the counted pairs it is an inactive link of."""
    out: dict[str, list[dict]] = {}
    for e in (agreement or {}).get("pairs", []):
        for link in e.get("inactive", []):
            out.setdefault(link, []).append(e)
    return out


def annotate(inactive: list[dict], validation: dict | None) -> list[dict]:
    """Inactive edge dicts (graphs: source, columns, target, why) with the path agreement words added to `why`. The
    same list, unchanged, when the validation has no path_agreement (the switch is off) or nothing matches."""
    links = by_link((validation or {}).get("path_agreement"))
    if not links:
        return inactive
    out = []
    for e in inactive:
        said = [s for x in links.get(f"{e['source']}.{'+'.join(e['columns'])} -> {e['target']}", [])
                if (s := sentence(x, f"{e['source']}.{'+'.join(e['columns'])} -> {e['target']}"))]
        out.append({**e, "why": e["why"] + "; " + "; ".join(said)} if said else e)
    return out


def agreement_of(validation: dict | None, source: str, columns, target: str) -> dict | None:
    """{outcome, agreement, compared, pair} for an inactive link in a counted pair (the first one), or None."""
    link = f"{source}.{'+'.join(columns)} -> {target}"
    found = by_link((validation or {}).get("path_agreement")).get(link)
    if not found:
        return None
    e = found[0]
    return {"outcome": e["outcome"], **({"agreement": e["agreement"]} if "agreement" in e else {}),
            "compared": e["compared"], "pair": e["id"], **({"role": e["role"]} if e.get("role") else {})}


_CYCLE_ORDER = {"differs": 0, "mostly_same": 1, "same": 2, "not_comparable": 3}


def mark_cycles(amb: dict, inactive: list[dict], validation: dict | None) -> dict:
    """analyze_schema's ambiguity.cycles (one per inactive link, in the same order): a cycle closed by a link of a
    counted pair gets path_agreement {outcome, agreement, compared}; the list is then sorted differs, mostly_same,
    same, then the cycles not counted, each group in its old order."""
    cycles = list(amb.get("cycles") or [])
    if len(cycles) != len(inactive):
        return amb
    marked = []
    for i, (c, e) in enumerate(zip(cycles, inactive)):
        a = agreement_of(validation, e["source"], e["columns"], e["target"])
        if a:
            c = {**c, "path_agreement": {k: a[k] for k in ("outcome", "agreement", "compared") if k in a}}
        marked.append((_CYCLE_ORDER.get((c.get("path_agreement") or {}).get("outcome"), 4), i, c))
    return {**amb, "cycles": [c for _, _, c in sorted(marked, key=lambda x: (x[0], x[1]))]}


def readme_lines(inactive: list, validation: dict | None, measures: list[dict] | None = None) -> list[str]:
    """semantic_model_draft's README: per inactive (Relationship, why) in a counted pair, what the count means for it.
    A shortcut (`same` with nothing reaching the target only through it) needs no USERELATIONSHIP; a second meaning
    (`differs`) gets the two ways to use a role, with a measure template."""
    lines: list[str] = []
    for r, _why in inactive:
        a = agreement_of(validation, r.source, r.source_cols, r.target)
        if not a:
            continue
        name = f"`{link_text(r)}`"
        if a["outcome"] == "same":
            entry = by_link((validation or {}).get("path_agreement"))[link_text(r)][0]
            mine_first = any(x.startswith(link_text(r) + " (") for x in entry.get("first", []))
            if not entry.get("only_first" if mine_first else "only_second"):
                lines.append(f"- {name} is a shortcut: the other path reaches the same row on every compared row, so "
                             "USERELATIONSHIP is not needed for it, and its column can be hidden. Same today is not same "
                             "for every future row; a person decides whether it stays.")
            else:
                lines.append(f"- {name} reaches rows the active path leaves empty; a combined column in gold "
                             "(COALESCE of the two values) would cover them. Not built here.")
        elif a["outcome"] == "mostly_same":
            lines.append(f"- {name}: the two paths mostly agree; the rows that differ are a finding to look at "
                         "(sample_rows), not a decision.")
        elif a["outcome"] == "differs":
            m = next((x for x in measures or [] if x.get("table") == r.source), None)
            base = f"[{m['name']}]" if m else "[Your measure]"
            dax = (f"CALCULATE({base}, USERELATIONSHIP('{r.source}'[{r.source_cols[0]}], "
                   f"'{r.target}'[{r.target_cols[0]}]))")
            lines.append(f"- {name} has a second meaning (role `{a.get('role', '')}`). Two ways to use it: (a) a measure "
                         f"over the inactive relationship, for example `{dax}`; (b) a dimension table of its own per role, "
                         "when both roles are used in one visual (a gold view per role; not built here).")
    return lines
