"""Gold views as materialized lake views (MLV): one wide view per fact table over the silver tables, generated from the
plan, with data quality rules that mirror the plan's keys and relationships. A Fabric PySpark notebook creates them;
nothing here talks to Fabric.

What the syntax and the rules rest on (MicrosoftDocs/fabric-docs a2de7f9, read 26 October 2026; learn.microsoft.com
/fabric/data-engineering/materialized-lake-views/...):
- create-materialized-lake-view.md (ms.date 09/30/2026): `CREATE [OR REPLACE] MATERIALIZED LAKE VIEW [IF NOT EXISTS]
  [workspace.lakehouse.schema].MLV_Identifier [( CONSTRAINT name CHECK (condition) [ON MISMATCH DROP | FAIL], ... )]
  [PARTITIONED BY (...)] [COMMENT "..."] [TBLPROPERTIES ("key"="val", ...)] AS select_statement`; OR REPLACE and IF NOT
  EXISTS can't be combined; names are case-insensitive and stored in lower case; all-uppercase schema names are not
  supported; no UDFs, no temporary views, no time travel in the SELECT.
- lakehouse-schemas.md: "Features like materialized lake views require schema-enabled lakehouses"; the get-started page
  asks for Fabric Runtime 1.3 and creates them with Spark SQL in a notebook.
- data-quality.md (03/18/2026): FAIL "stops MLV refresh at the first constraint violation. This is the default
  behavior"; DROP "continues processing and removes records that violate the constraint. The lineage view shows the
  count of dropped records." refresh-materialized-lake-view.md: only deterministic built-in functions in constraints.
- Status: materialized lake views are generally available since September 2026 (fundamentals/whats-new.md); data
  quality constraints, optimal refresh and time-based schedules carry no preview label; REFRESH_HINT, event-triggered
  schedules, the PySpark authoring API and the notebook utility are preview and are not used here.
- schedule-lineage-run.md (09/08/2026): the schedule is set in the lakehouse (Manage materialized lake views -> Manage
  schedules); materialized-lake-views-public-api.md and fabric-rest-api-specs a96c37a lakehouse/swagger.json:
  `POST /workspaces/{id}/lakehouses/{id}/jobs/refreshMaterializedLakeViews/instances` (run now; Lakehouse.Execute.All or
  Item.Execute.All) and `.../refreshMaterializedLakeViews/schedules` (also Lakehouse.ReadWrite.All or Item.ReadWrite.All;
  one active refresh schedule per lineage).

Every rule is DROP: a row that breaks one is left out of the view and counted in the lineage view, which is what the
silver notebook's quarantine does one layer down; FAIL would stop the whole refresh on one row. n209: a relationship's
rule (`(ref IS NULL) OR (found IS NOT NULL)`) needs the joined table's key column, which the view no longer outputs (it
equals the referencing column), and a CHECK sees only the view's own columns; so it is the WHERE of the SELECT, with the
same rows left out, and the check notebook's rows before and after the join count them instead of the lineage view. A CHECK sees one row
at a time, so a key's uniqueness cannot be a constraint: the silver tables are de-duplicated on a key that was declared,
given or counted in the rows; a key guessed from names keeps every row (n208), and the check notebook counts it and the
rows and sums of each view, so a join that repeats rows is seen there.

`spec()` is the plan of the views as data; `statements()` the SQL; `notebook_source()` the notebook; `run_select()`
executes a view's SELECT on any DB-API connection (the tests use SQLite and a local Spark).
"""
from __future__ import annotations

import heapq
import json
import re

from . import notebook as _nb
from .codegen import comment as _comment, one_line as _one_line, py_literal as _py_literal, sql_comment as _sql_comment
from . import privacy as _privacy
from .graphs import certainty
from .infer import CROSS_RULES, Plan, PlanInputError, RULES
from .prefixed_names import in_schema

DEFAULT_SCHEMA = "gold"
GOLD_TOKEN, SILVER_TOKEN = "{GOLD_SCHEMA}", "{SILVER_SCHEMA}"      # in the notebook's SQL, replaced by the parameters' values
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,99}\Z")
PROPERTY = "krusgraph.gold"


def q(name: str) -> str:
    """A Spark SQL identifier in backticks."""
    return "`" + str(name).replace("`", "``") + "`"


def _rule_text(rule: str) -> str:
    return (RULES.get(rule) or CROSS_RULES.get(rule, rule)).split(";")[0].split(" — ")[0]


def _rule_said(plan: Plan, rule: str, table: str) -> str:
    """The rule and what it means. E2E1: a pack link by its own pack's name (Fortnox pack), not as the SAP pack."""
    said = plan.label(rule, table)
    return f"rule {said}" if said != rule else f"rule {rule}: {_rule_text(rule)}"


def _label(plan: Plan, r) -> dict:
    said = plan.label(r.rule, r.source)
    return {"rule_label": said} if said != r.rule else {}


def _constraint_name(*parts: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", "_".join(parts).lower()).strip("_")[:120]


def safest_tree(plan: Plan, fact: str, within: set[str] | None = None) -> list[dict]:
    """From the fact, every table reachable by many-to-one steps, each over its safest path (Dijkstra on 1/certainty,
    graphs.WEIGHTS: declared and confirmed links first, then R1, R2, R3/R4). Steps in join order (a table's parent is
    joined before it). `within` keeps the walk to those tables (the ones a silver notebook built for `tables` holds)."""
    by_source: dict[str, list] = {}
    for r in plan.relationships:
        if r.target in plan.keys and r.source != r.target and (within is None or r.target in within):
            by_source.setdefault(r.source, []).append(r)
    best: dict[str, float] = {fact: 0.0}
    via: dict[str, tuple[str, object]] = {}
    heap = [(0.0, fact)]
    while heap:
        d, t = heapq.heappop(heap)
        if d > best.get(t, float("inf")) + 1e-12:
            continue
        for r in sorted(by_source.get(t, []), key=lambda x: (x.target, x.source_cols)):
            nd = d + 1 / certainty(r)
            if nd < best.get(r.target, float("inf")) - 1e-12:
                best[r.target] = nd
                via[r.target] = (t, r)
                heapq.heappush(heap, (nd, r.target))
    order = sorted(via, key=lambda t: (best[t], t))
    return [{"from": via[t][0], "to": t, "rel": via[t][1], "cost": round(best[t], 4)} for t in order]


def view_names(views: list[dict], reserved: set[str] = frozenset()) -> dict[str, str]:
    """NAMEFIX3: {table: view name}, unique in any case, by graphql.field_names' rule (ontology.unique_names). A view is
    named `<gold>.<table>` in lower case, as Fabric stores a materialized lake view's name ("case-insensitive and stored
    in lowercase", create-materialized-lake-view.md), so tables `Orders` and `orders` (possible where the source tells
    names apart by case) would get one view. The table already named as its view (`orders`) keeps the name, else the
    first view in order, and each other one gets `_2`, `_3`, ... skipping names a view or `reserved` has. Views that
    share no name keep theirs."""
    from .unique_names import unique_names
    return unique_names([(v["fact"], v["name"], v["name"].split(".", 1)[1] == v["fact"]) for v in views], reserved, fold=str.lower)


def renamed_views(s: dict) -> list[dict]:
    """NAMEFIX3: the views of a spec whose name is not the usual `<gold>.<table>` because another view has it:
    [{view, table, usual, shared_with, words}]; empty for a spec without such a pair."""
    out = []
    every = all_views(s)
    for v in every:
        usual = f"{s['gold_schema']}.{v['fact']}".lower()
        if v["name"] != usual:
            other = next((x["fact"] for x in every if x is not v and x["name"] == usual), None)
            out.append({"view": v["name"], "table": v["fact"], "usual": usual, "shared_with": other,
                        "words": f"the gold view of {v['fact']} is {v['name']}, because "
                                 + (f"the view of {other} is {usual}" if other else f"{usual} is taken")
                                 + " and a materialized lake view's name is stored in lower case"})
    return out


def _unique_rule_names(rules: list[dict]) -> None:
    """NAMEFIX3: a view's constraints and join rules (filters) with names unique in any case, in place: the first keeps
    its name and each later one with the same name gets `_2`, `_3`, ... (ontology.unique_names). Two joins to tables
    whose names differ only in case, or a name cut at 120 characters, gave two rules one name."""
    from .unique_names import unique_names
    got = unique_names([(i, r["name"], False) for i, r in enumerate(rules)], fold=str.lower)
    for i, r in enumerate(rules):
        r["name"] = got[i]


def _unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        k = n.lower()
        seen[k] = seen.get(k, 0) + 1
        out.append(n if seen[k] == 1 else f"{n}_{seen[k]}")
    return out


def spec(plan: Plan, info: dict, silver_schema: str = "silver", gold_schema: str = DEFAULT_SCHEMA, tables: list[str] | None = None,
         show_personal_data: bool = False, within: list[str] | None = None, dimensions: bool = False,
         changes: dict | None = None, _view_names: dict | None = None) -> dict:
    """The views as data. Raises PlanInputError when the lakehouse has no schemas (MLV needs them), a schema name will
    not do, or a target would be a source or silver table. DPM1: `dimensions` adds one view per dimension table with a
    key (`dimension_views`), so a semantic model can read a star schema from gold alone. LFD3: `changes` (changes.apply's
    ok answer) puts its add_column changes in (apply_changes); without it, or with an empty list, the spec is as it was.
    NAMEFIX3: two tables whose views would get one name (`Orders` and `orders`: a view's name is stored in lower case)
    get their own (view_names), and each view's rule names are unique (_unique_rule_names); `_view_names` is that
    answer, given back to build the views again under it."""
    from . import graphs
    schema = info.get("schema") or plan.schema.schema
    gold_schema, silver_schema = (gold_schema or "").strip(), (silver_schema or "").strip()
    if not info.get("schemas_enabled", True):
        raise PlanInputError("materialized lake views need a lakehouse created with schemas (Lakehouse schemas); this one has none. "
                             "Create a lakehouse with schemas and add the tables as shortcuts, or T-SQL views with create_views.")
    for label, value in (("gold_schema", gold_schema), ("silver_schema", silver_schema)):
        if not _IDENT.match(value or ""):
            raise PlanInputError(f"{label}: letters, digits and underscores, starting with a letter")
        if value.isupper():
            raise PlanInputError(f"{label}: all-uppercase schema names are not supported for materialized lake views; use lower case")
    # materialized lake view names "are case-insensitive and stored in lowercase" (create-materialized-lake-view.md): one
    # spelling everywhere, so the notebook's guard checks exactly the name its CREATE statement writes
    gold_schema, silver_schema = gold_schema.lower(), silver_schema.lower()
    from . import multi_schema
    own = {x.lower() for x in [schema, *multi_schema.parts(schema)]}          # MLA: each schema of a combined plan
    if gold_schema.lower() in own | {silver_schema.lower()}:
        raise PlanInputError(f"gold_schema {gold_schema!r} is the {'source' if gold_schema.lower() in own else 'silver'} schema; "
                             "the gold views need a schema of their own")
    roles = graphs.analyze(plan)["roles"]
    facts = [t.name for t in plan.schema if roles[t.name]["role"] == "fact"]
    if tables:
        names = {t.name.lower(): t.name for t in plan.schema}
        missing = [t for t in tables if t.lower() not in names]
        if missing:
            raise PlanInputError("tables: not in the schema: " + ", ".join(repr(m) for m in missing))
        wanted = {names[t.lower()] for t in tables}
        not_facts = sorted(wanted - set(facts))
        if not_facts:
            raise PlanInputError("tables: only fact tables get a gold view; not a fact table in the plan: " + ", ".join(not_facts)
                                 + " (analyze_schema shows the roles)")
        facts = [f for f in facts if f in wanted]
    inside = None
    if within:
        names = {t.name.lower(): t.name for t in plan.schema}
        inside = {names[t.lower()] for t in within if t.lower() in names}
        facts = [f for f in facts if f in inside]
    flagged = _privacy.personal_columns(plan.schema)
    sources = {multi_schema.source_object(schema, t.name).lower() for t in plan.schema}
    silver = {f"{silver_schema}.{t.name}".lower() for t in plan.schema}
    views, omitted, kept, levels = [], [], [], []
    from . import amounts as _amounts, combined_keys as _combined
    header_amounts = _amounts.columns(plan)
    comb = _combined.columns(plan, within) if dimensions else {}      # DPM1: what the model relates on for composite keys
    for fact in sorted(facts, key=str.lower):
        target = (_view_names or {}).get(fact) or f"{gold_schema}.{fact}".lower()
        base = target.split(".", 1)[1]                      # NAMEFIX3: the rule names follow the view's own name
        if target in sources or target in silver:
            raise PlanInputError(f"the gold view for {fact} would be {target}, which is a {'source' if target in sources else 'silver'} table; "
                                 "choose another gold_schema")
        steps = safest_tree(plan, fact, inside)
        alias = {fact: "f"}
        for i, s in enumerate(steps, 1):
            alias[s["to"]] = f"d{i}"
        needed = {(fact, c.lower()) for c in plan.keys.get(fact, ([], ""))[0]}
        for s in steps:
            needed |= {(s["from"], c.lower()) for c in s["rel"].source_cols} | {(s["to"], c.lower()) for c in s["rel"].target_cols}
        # n209 (founder, shop sample): a joined table's column that is a target column of the join step that brought it in
        # equals the referencing column (the join condition), so it is not output again: no orders_order_id next to
        # order_id. `keys_once` says, per left-out key column, which output column holds its value (followed back through
        # a chain: a later step may reference a key column that is itself left out).
        same: dict[tuple[str, str], tuple[str, str]] = {}
        for s in steps:
            for a, b in zip(s["rel"].source_cols, s["rel"].target_cols):
                ref = (s["from"], a.lower())
                same[(s["to"], b.lower())] = same.get(ref, ref)
        columns, out_names = [], []
        for t in [fact] + [s["to"] for s in steps]:
            for c in plan.schema[t].column_names:
                if t != fact and (t, c.lower()) in same:
                    continue
                if t != fact and (t, c) in header_amounts and (t, c.lower()) not in needed:
                    # the total that doubles (amounts.py): one row per fact row repeats this amount once per fact row
                    levels.append({"view": target, "table": t, "column": c,
                                   "why": f"{t}.{c} is an amount on {t}, and this view has one row per {fact} row, so it would repeat "
                                          f"once per {fact} row and a SUM over the view would count it several times; order amount and "
                                          f"line amount are different levels. Take it from {t} itself (its own view, if it is a fact table)"})
                    continue
                f = flagged.get((t, c))
                if f and not show_personal_data and (t, c.lower()) not in needed:
                    omitted.append({"view": target, "table": t, "column": c, **f})
                    continue
                if f and not show_personal_data:
                    kept.append({"view": target, "table": t, "column": c, **f, "why_kept": "a key or join column of this view"})
                columns.append({"table": t, "column": c, "alias": alias[t], "personal": f})
                sc = in_schema(plan.schema, t, c)                   # TB3: VBAK~VBELN is selected AS VBELN
                out_names.append(sc if t == fact else f"{t}_{sc}")
        for t in ([fact] + [s["to"] for s in steps]) if comb else []:   # DPM1: the combined key columns silver wrote (n226)
            for c in comb.get(t, []):
                if t != fact and c.name == _combined.key_column(plan, t, comb):
                    continue                                    # equals the reference that joined it, as a key column does
                columns.append({"table": t, "column": c.name, "alias": alias[t], "personal": None, "combined": list(c.columns)})
                out_names.append(c.name if t == fact else f"{t}_{c.name}")
        for col, name in zip(columns, _unique(out_names)):
            col["as"] = name
        out_of = {(c["table"], c["column"].lower()): c["as"] for c in columns}
        keys_once = [{"table": t, "column": next(x for x in plan.schema[t].column_names if x.lower() == c), "same_as": out_of[ref]}
                     for (t, c), ref in same.items() if ref in out_of]
        constraints = []
        key, key_rule = plan.keys.get(fact, ([], None))
        if key:
            constraints.append({"name": _constraint_name(base, "key", "present"),
                                "check": " AND ".join(f"{q(out_of[(fact, c.lower())])} IS NOT NULL" for c in key),
                                "why": f"the key of {fact} is {' + '.join(key)} ({_rule_said(plan, key_rule, fact)}); a row without it "
                                       "identifies nothing"})
        filters = []
        for s in steps:
            r = s["rel"]
            # n209: the rule of each join (a row whose reference finds no row is dropped, a NULL reference is kept) is the
            # same predicate as before, `(ref IS NULL) OR (found IS NOT NULL)`, now on the joined tables' columns in the
            # SELECT's WHERE: a CHECK constraint sees only the view's output columns, and the found key column is no longer
            # one of them. The check notebook still compares the rows before and after the join.
            fl = {"name": _constraint_name(base, *([] if s["from"] == fact else [s["from"]]),
                                           *[in_schema(plan.schema, s["from"], c) for c in r.source_cols], "in", s["to"]),
                  "ref": [[alias[s["from"]], c] for c in r.source_cols], "found": [[alias[s["to"]], c] for c in r.target_cols],
                  "why": f"{s['from']}.{'+'.join(r.source_cols)} points at {s['to']}.{'+'.join(r.target_cols)} ("
                         f"{_rule_said(plan, r.rule, r.source)}" + (f"; {r.note}" if r.note else "") + "); a row whose reference finds no "
                         f"{s['to']} is dropped, a NULL reference is kept (it says unknown, not wrong)"}
            # WB1 (F8): SAP's initial value is no reference, as in silver (AP2): a blank in a `blank` column, zeros only in an
            # `initial` one. Without this a VBPA row with a blank KUNNR or PARNR found no partner and was dropped from gold.
            from .silver import _blank_rule
            blank_rule = _blank_rule(r)
            for kind in ("blank", "initial"):
                if blank_rule.get(kind):
                    fl[kind] = [[alias[s["from"]], c] for c in blank_rule[kind]]
            fl["check"] = filter_sql(fl)
            filters.append(fl)
        _unique_rule_names(constraints + filters)
        views.append({"fact": fact, "name": target, "why": f"{fact} is a fact table ({roles[fact]['why'].split(';')[0]}); one row per {fact} "
                      f"row with {len(steps)} table(s) joined in over the safest many-to-one paths",
                      "joins": [{"from": s["from"], "to": s["to"], "on": [f"{a} = {b}" for a, b in zip(s["rel"].source_cols, s["rel"].target_cols)],
                                 "rule": s["rel"].rule, **_label(plan, s["rel"]), "certainty": certainty(s["rel"]), "alias": alias[s["to"]], "from_alias": alias[s["from"]],
                                 "source_cols": list(s["rel"].source_cols), "target_cols": list(s["rel"].target_cols)} for s in steps],
                      "columns": columns, "constraints": constraints, "filters": filters, "keys_once": keys_once,
                      "tables": [fact] + [s["to"] for s in steps]})
    dims = _dimension_views(plan, roles, gold_schema, sources | silver, inside, flagged, show_personal_data, omitted, comb,
                            names=_view_names) if dimensions else []
    # GOLD2 (a tester's run of 18 December 2026: 10 of 10 keys, no link, an empty gold schema and nothing said): with no
    # fact table, one entity view per table with a key (the dimension views' shape, any role), and the reason in words.
    # Not when `tables` names fact tables (refused above); an explicit list never gets views it did not ask for.
    entity, no_fact = [], None
    if not facts and not tables:
        have = {v["fact"] for v in dims}
        entity = _dimension_views(plan, roles, gold_schema, sources | silver, inside, flagged, show_personal_data, omitted,
                                  comb or _combined.columns(plan, within), any_role=True, skip=have, names=_view_names)
        no_fact = no_fact_reason(plan, roles, inside, [v["fact"] for v in entity], [v["fact"] for v in dims])
    if _view_names is None:                                 # NAMEFIX3: two views with one name are built again apart
        named = view_names(views + dims + entity, sources | silver)
        if any(named[v["fact"]] != v["name"] for v in views + dims + entity):
            return spec(plan, info, silver_schema, gold_schema, tables, show_personal_data, within, dimensions, changes,
                        _view_names=named)
    owner = f"{info.get('item_id') or info.get('item_name') or 'lakehouse'}/{schema}"
    flow = _flow_view(plan, facts, gold_schema, silver_schema, info, sources | silver)   # SR3: the SAP process flow
    out = {**({"dimension_views": dims} if dimensions else {}), **({"entity_views": entity} if entity else {}),
           **({"no_fact": no_fact} if no_fact else {}), **({"sap_flow": flow} if flow else {}), "source": {"item": info.get("item_name") or "", "item_id": info.get("item_id") or "", "workspace_id": info.get("workspace_id") or "",
                       "schema": schema, "tables": sorted(t.name for t in plan.schema)},
            "silver_schema": silver_schema, "gold_schema": gold_schema, "owner": owner, "views": views,
            **({"silver_lakehouse": info["silver_from"]["lakehouse"]} if info.get("silver_from") else {}),   # SM6
            "header_amounts_left_out": levels,
            "personal_data": {"shown": bool(show_personal_data), "omitted": omitted, "kept_for_joins": kept,
                              "flagged": _privacy.findings({k: v for k, v in flagged.items() if k[0] in {t for v in views + dims for t in v["tables"]}})}}
    out = apply_changes(out, changes) if changes else out
    from . import image_columns as _images
    out = _images.apply_to_gold(out, plan) if _images.on() else out      # BIN2: off by default, the spec as before
    from . import gold_totals as _totals
    return _totals.apply_to_gold(out, plan) if _totals.on() else out     # GOLDSUM1: off by default, the spec as before


def no_fact_reason(plan: Plan, roles: dict, inside: set[str] | None = None, entity: list[str] | None = None,
                   dims: list[str] | None = None) -> dict:
    """GOLD2: why a plan has no fact table, in words a person can act on: {kind: "no_fact", words, why: [...], fix: [...],
    tables, keyed, links, entity_views}. From the plan itself (its keys, its relationships, graphs.roles' own reasons);
    with no link at all, which name rules found nothing and why (R0 declared keys, R2's bare `id`, R3's composite keys),
    and the links the rows proposed but did not apply (plan.proposed, R5/R6)."""
    names = [t.name for t in plan.schema if inside is None or t.name in inside]
    keyed = [t for t in names if plan.keys.get(t, ([], ""))[0]]
    links = [r for r in plan.relationships if r.source in names and r.target in names and r.source != r.target]
    entity, dims = list(entity or []), list(dims or [])
    why, fix = [], []
    if not links:
        head = (f"No links between these tables were found, so no table is a fact table: gold holds no fact view, and there are no "
                "data product suggestions")
        why.append(f"{len(keyed)} of {len(names)} table(s) have a key, and no rule found a column in one table that points at another's key.")
        why.append("R0: the source declares no foreign keys (a lakehouse table has none).")
        bare = sorted(t for t in keyed if [c.lower() for c in plan.keys[t][0]] == ["id"])
        if bare:
            why.append(f"R2 does not link on a key named just `id`, and {len(bare)} table(s) are keyed by `id` ({', '.join(bare[:6])}"
                       + (", ..." if len(bare) > 6 else "") + "); R1 needs a column named after the table, such as `customer_id` for customers.")
        else:
            why.append("R1, R2 and R4: no column is named after another table (such as `customer_id` for customers) or after "
                       "another table's key column.")
        if any(len(plan.keys[t][0]) > 1 for t in keyed):
            why.append("R3: no table holds every column of another table's composite key.")
        props = [x for x in getattr(plan, "proposed", []) or [] if x.get("rule") == "R6" or str(x.get("reason", "")).startswith("the rows fit")]
        if props:
            why.append(f"The rows proposed {len(props)} link(s) that were not applied (R5/R6: the name gives no support, or the rows fit "
                       "several tables): " + "; ".join(f"{x['source']}.{'+'.join(x['source_cols'])} -> {x['target']}" for x in props[:5])
                       + (" ..." if len(props) > 5 else "") + ".")
            fix.append("Accept a proposed link on Decide (It points to ...); gold, the fact tables and the suggestions follow the links you accept.")
        else:
            fix.append("Choose Check against the rows: it counts code and reference columns in the rows (R5, R6) and proposes the links it finds.")
        fix.append("Or rename the reference columns after the table they point at (`customer_id` for customers) and read the "
                   "tables again.")
    else:
        head = "No table in this plan was found to be a fact table, so gold holds no fact view"
        why.append("A fact table is one nothing points at, with at least one reference out and either two references out or "
                   "mostly numbers and dates among its other columns.")
        for t in names[:8]:
            why.append(f"{t}: {roles[t]['role']} ({roles[t]['why']}).")
        fix.append("Check the links on Decide: a table of events (orders, lines, bookings) becomes a fact table once it points at two "
                   "tables, or at one with mostly numbers and dates; numbers loaded as text count as text.")
    if entity:
        words = (f"{head}. Gold holds {len(entity) + len(dims)} entity or dimension view(s) instead, one per table with a key, "
                 "each table's own columns with nothing joined.")
    elif dims:
        words = f"{head}. Gold holds only the {len(dims)} dimension view(s)."
    else:
        words = f"{head}. Gold will hold 0 views: no table has a key Krusgraph can use."
        fix.insert(0, "Give a key on Decide for the tables you want in gold.")
    return {"kind": "no_fact", "words": words, "why": why, "fix": fix, "tables": len(names), "keyed": len(keyed),
            "links": len(links), "entity_views": entity}


def _flow_view(plan: Plan, facts: list[str], gold_schema: str, silver_schema: str, info: dict, taken: set[str]) -> dict | None:
    """Round SR3: the gold view of the SAP process flow (sap_flow.view), one row per order item with the flow's flags,
    when VBAP is one of the fact tables this spec covers and VBFA is in the plan. None otherwise, and the spec is as it was."""
    from . import sap_flow
    if not sap_flow.applies(plan) or sap_flow._T(plan).name.get("VBAP") not in facts:
        return None
    lh = (info.get("silver_from") or {}).get("lakehouse")
    at = f"{q(lh)}.{q(silver_schema)}" if lh else q(silver_schema)
    v = sap_flow.view(plan, lambda t: f"{at}.{q(t)}", q)
    target = f"{gold_schema}.{sap_flow.VIEW}"
    if v is None or target in taken:
        return None
    return {**v, "name": target}


def flow_sql(s: dict) -> str:
    """Round SR3: the CREATE of the flow view, after the rule that motivates it."""
    v = s["sap_flow"]
    gold, name = v["name"].split(".", 1)
    lines = [_sql_comment(f"{v['why']}.")] + [_sql_comment(f"{f['column']}: {f['why']}") for f in v["flags"]]
    lines.append(f"CREATE OR REPLACE MATERIALIZED LAKE VIEW {q(gold)}.{q(name)}")
    lines.append('COMMENT "' + _one_line(f"Krusgraph gold view of the SAP process flow from {s['silver_schema']}, rule "
                                         f"{v['rule']}; one row per order item").replace('"', "'") + '"')
    lines.append(f'TBLPROPERTIES ("{PROPERTY}"="' + s["owner"].replace("\\", "\\\\").replace('"', "'") + '")')
    lines.append("AS")
    lines.append(v["select"])
    return "\n".join(lines)


def apply_changes(s: dict, applied: dict | None) -> dict:
    """LFD3: the views with the change list's add_column changes in them, as a new dict (changes.apply's ok answer). The
    view of the change's table (its fact view, or its dimension view) joins the tables of the change's `via` path, step by
    step, and selects the columns as `<from>_<column>`. A step the view already joins (the same link from the same table)
    is reused, so a column the view already carries is not repeated; a new step is a LEFT JOIN with no rule in the WHERE,
    so no row is left out, and every step is many-to-one (or a one-to-one link), which validate checked, so no row is
    repeated. A name another column already has gets `_via_<the first link's columns>`. Without add_column the spec is
    returned as it is. LFD7: the add_column changes are also kept as `change_list`, which the parameters cell carries as
    CHANGE_LIST and read_changes reads back."""
    import copy
    from . import changes as _changes
    adds = _changes.of_type(applied, "add_column")
    if not adds:
        return s
    out = copy.deepcopy(s)
    listed = []
    for a in adds:
        c, cid, steps = a["change"], a["id"], a["resolved"]["steps"]
        entry = {"id": cid, "table": c["table"], "from": c["from"], "columns": list(c["columns"]), "path": a["resolved"]["path"], "views": []}
        for view in [v for v in all_views(out) if v["fact"] == c["table"]]:
            alias, used = "f", [j["alias"] for j in view["joins"]]
            for st in steps:
                same = next((j for j in view["joins"] if j["from_alias"] == alias and j["to"] == st["to"]
                             and [x.lower() for x in j["source_cols"]] == [x.lower() for x in st["columns"]]
                             and [x.lower() for x in j["target_cols"]] == [x.lower() for x in st["to_columns"]]), None)
                if same is not None:
                    alias = same["alias"]
                    continue
                new = f"c{sum(1 for x in used if re.fullmatch(r'c[0-9]+', x)) + 1}"
                used.append(new)
                view["joins"].append({"from": st["from"], "to": st["to"], "on": [f"{x} = {y}" for x, y in zip(st["columns"], st["to_columns"])],
                                      "rule": st["rule"], "certainty": None, "alias": new, "from_alias": alias,
                                      "source_cols": list(st["columns"]), "target_cols": list(st["to_columns"]), "change": cid})
                if st["to"] not in view["tables"]:
                    view["tables"].append(st["to"])
                alias = new
            names = {x["as"].lower() for x in view["columns"]}
            added, present = [], []
            for col in c["columns"]:
                have = next((x for x in view["columns"] if x["alias"] == alias and x["column"].lower() == col.lower()), None)
                if have is not None:
                    have.setdefault("changes", []).append(cid)
                    present.append(have["as"])
                    continue
                name = f"{c['from']}_{col}"
                if name.lower() in names:
                    name = f"{name}_via_{'_'.join(steps[0]['columns'])}"
                name = _unique([*[x['as'] for x in view["columns"]], name])[-1]
                names.add(name.lower())
                view["columns"].append({"table": c["from"], "column": col, "alias": alias, "personal": None, "as": name, "changes": [cid]})
                added.append(name)
            entry["views"].append({"view": view["name"], "added": added, **({"already_in_view": present} if present else {})})
        if not entry["views"]:
            entry["not_applied"] = f"{c['table']} has no gold view here (a fact table gets one; a dimension table with dimensions=true)"
        listed.append(entry)
    out["changes"] = listed
    out["change_list"] = [{"id": a["id"], "change": a["change"]} for a in adds]
    return out


def read_changes(definition) -> list[dict]:
    """LFD7: the add_column changes a gold views notebook applies, read back from the CHANGE_LIST line of its parameters
    cell (silver.read_notebook_list). [{"id", "change"}] in order; [] for a notebook without one."""
    from .silver import read_notebook_list
    return read_notebook_list(definition)


def _dimension_views(plan: Plan, roles: dict, gold_schema: str, taken: set[str], inside: set[str] | None, flagged: dict,
                     show_personal_data: bool, omitted: list[dict], comb: dict | None = None, any_role: bool = False,
                     skip: set[str] | frozenset = frozenset(), names: dict | None = None) -> list[dict]:
    """DPM1 (the founder, 21 November 2026: "should we not use the data products for the semantic model?"): one view per
    dimension table (graphs' role) whose key is one column, over its silver table, with its own columns only (personal
    data left out as in the fact views, its key kept) and the key-present rule. The fact views already carry the
    dimensions' columns they join; these views are the dimension side of the star schema the model reads, so the model
    reads gold alone. A composite key (SAP's MANDT + KUNNR) counts as one column when silver writes its combined key
    column (combined_keys.py, n226), which the view then carries. A table without such a key is no one side of a
    relationship and gets no view. GOLD2: `any_role` (a plan with no fact table) takes every table with such a key,
    whatever its role, a composite key too (its rule holds every key column), as an entity view (kind "entity"); `skip` leaves out tables that already have a view."""
    from . import combined_keys as _combined
    comb = comb or {}
    out = []
    for t in sorted(plan.schema, key=lambda x: x.name.lower()):
        key, key_rule = plan.keys.get(t.name, ([], None))
        one = len(key) == 1 or (len(key) > 1 and (any_role or _combined.key_column(plan, t.name, comb) is not None))
        if (not any_role and roles[t.name]["role"] != "dimension") or not one or (inside is not None and t.name not in inside) \
                or t.name in skip:
            continue
        target = (names or {}).get(t.name) or f"{gold_schema}.{t.name}".lower()     # NAMEFIX3: view_names
        if target in taken:
            raise PlanInputError(f"the gold view for {t.name} would be {target}, which is a source or silver table; choose another gold_schema")
        columns = []
        for c in t.column_names:
            f = flagged.get((t.name, c))
            if f and not show_personal_data and c.lower() not in {k.lower() for k in key}:
                omitted.append({"view": target, "table": t.name, "column": c, **f})
                continue
            columns.append({"table": t.name, "column": c, "alias": "f", "personal": f, "as": in_schema(plan.schema, t.name, c)})
        columns += [{"table": t.name, "column": c.name, "alias": "f", "personal": None, "as": c.name, "combined": list(c.columns)}
                    for c in comb.get(t.name, [])]
        why = (f"{t.name} has a key and this plan has no fact table ({roles[t.name]['role']}: {roles[t.name]['why'].split(';')[0]}); "
               f"an entity view (no fact table found): one row per {t.name} row, its own columns, nothing joined" if any_role else
               f"{t.name} is a dimension table ({roles[t.name]['why'].split(';')[0]}); one row per {t.name} row, the "
               "dimension side of the star schema the semantic model reads")
        out.append({"kind": "entity" if any_role else "dimension", "fact": t.name, "name": target, "why": why,
                    "joins": [], "columns": columns, "filters": [], "keys_once": [], "tables": [t.name],
                    "constraints": [{"name": _constraint_name(target.split(".", 1)[1], "key", "present"),
                                     "check": " AND ".join(f"{q(in_schema(plan.schema, t.name, k))} IS NOT NULL" for k in key),
                                     "why": f"the key of {t.name} is {' + '.join(key)} ({_rule_said(plan, key_rule, t.name)}); a row "
                                            "without it identifies nothing"}]})
    return out


def all_views(s: dict) -> list[dict]:
    """DPM1: the fact views and, when the spec has them, the dimension views: everything the notebook creates."""
    return list(s["views"]) + list(s.get("dimension_views") or []) + list(s.get("entity_views") or [])


def filter_sql(fl: dict, quote=q) -> str:
    """n209: one join's rule as a predicate on the aliases of the SELECT: `(f.ref IS NULL) OR (d1.key IS NOT NULL)`.
    WB1: for a SAP pack join, SAP's blank (and an optional field's zeros) counts as no reference, like NULL (AP2)."""
    if fl.get("kind"):                                             # GOLDSUM1: a deleted row, another SAP client
        from .gold_totals import filter_sql as _special
        return _special(fl, quote)
    none = [f"{a}.{quote(c)} IS NULL" for a, c in fl["ref"]]
    none += [f"TRIM({a}.{quote(c)}) = ''" for a, c in fl.get("blank", [])]
    none += [f"REPLACE(TRIM({a}.{quote(c)}), '0', '') = ''" for a, c in fl.get("initial", [])]
    return ("(" + " OR ".join(none) + ") OR ("
            + " AND ".join(f"{a}.{quote(c)} IS NOT NULL" for a, c in fl["found"]) + ")")


def where_sql(view: dict, quote=q, comments: bool = False) -> str:
    """n209: the WHERE of a view's SELECT, one join rule per line, each after its reason when `comments` (empty when the
    view joins nothing). The first reason stands before the WHERE: a comment right after the keyword is not read by
    every SQL parser (sqlglot's Databricks dialect)."""
    out = []
    for i, fl in enumerate(view.get("filters", [])):
        if comments:
            out.append(_sql_comment(fl["why"], "    -- "))
        out.append(f"{'WHERE' if i == 0 else '    AND'} ({filter_sql(fl, quote)})")
    return ("\n" + "\n".join(out)) if out else ""


def select_sql(view: dict, silver_schema: str, quote=q, comments: bool = False, silver_lakehouse: str | None = None) -> str:
    """SM6: `silver_lakehouse` (another lakehouse of the workspace) reads the silver tables by their three-part name."""
    cols = ",\n    ".join(f"{c['alias']}.{quote(c['column'])} AS {quote(c['as'])}" for c in view["columns"])
    if view.get("images"):                                         # BIN2: a data URI per picture in a binary column
        from .image_columns import spark_sql
        cols += "".join(f",\n    {spark_sql(i['alias'] + '.' + quote(i['column']))} AS {quote(i['as'])}" for i in view["images"])
    if view.get("signed") or view.get("kept_links"):               # GOLDSUM1: the signed amounts and the missing links
        from .gold_totals import computed_sql
        cols += "".join(f",\n    {e} AS {quote(n)}" for e, n in computed_sql(view, quote))
    at = f"{quote(silver_lakehouse)}.{quote(silver_schema)}" if silver_lakehouse else quote(silver_schema)
    where = where_sql(view, quote, comments).replace("{SILVER}", f"{at}.")
    joins = "".join(f"\n    LEFT JOIN {at}.{quote(j['to'])} AS {j['alias']} ON "
                    + " AND ".join(f"{j['from_alias']}.{quote(a)} = {j['alias']}.{quote(b)}" for a, b in zip(j["source_cols"], j["target_cols"]))
                    for j in view["joins"])
    return f"SELECT\n    {cols}\nFROM {at}.{quote(view['fact'])} AS f{joins}{where}"


def create_sql(view: dict, s: dict) -> str:
    """CREATE OR REPLACE MATERIALIZED LAKE VIEW with one CONSTRAINT per rule, each preceded by the rule that motivates it."""
    gold, name = view["name"].split(".", 1)
    lines = [_sql_comment(f"{view['why']}.")]
    lines += [_sql_comment(f"join {j['from']}.{'+'.join(j['source_cols'])} -> {j['to']}.{'+'.join(j['target_cols'])}: rule {j.get('rule_label') or j['rule']}"
                           + (f"; for change {j['change']} (add_column), a LEFT JOIN that leaves no row out" if j.get("change") else ""))
              for j in view["joins"]]
    lines += [_sql_comment(f"{c['as']}: {c['table']}.{c['column']}, added by change {', '.join(c['changes'])} (add_column)")
              for c in view["columns"] if c.get("changes")]
    lines += [_sql_comment(f"{i['as']}: the picture in {i['table']}.{i['column']} as a data URI for Power BI (JPEG, PNG, GIF or BMP, "
                           f"read from the first bytes); NULL for anything else or above the length limit (BIN2)")
              for i in view.get("images") or []]
    lines += [_sql_comment(f"{x['as']}: {x['from']} with SAP's sign: credit memos and cancellations minus, pro forma and invoice lists 0 (GOLDSUM1)")
              for x in view.get("signed") or []]
    lines += [_sql_comment(f"{view['missing_links']}: names the link when {k['said']}; {k['why']}") for k in view.get("kept_links") or []]
    lines.append(f"CREATE OR REPLACE MATERIALIZED LAKE VIEW {q(gold)}.{q(name)}")
    if view["constraints"]:
        lines.append("(")
        for i, c in enumerate(view["constraints"]):
            lines.append(_sql_comment(c["why"], "    -- "))
            lines.append(f"    CONSTRAINT {c['name']} CHECK ({c['check']}) ON MISMATCH DROP" + ("," if i < len(view["constraints"]) - 1 else ""))
        lines.append(")")
    kind = {"dimension": "dimension ", "entity": "entity "}.get(view.get("kind") or "", "")
    comment = (f"Krusgraph gold {kind}view of {view['fact']} from {s['silver_schema']}, "
               "generated from the plan; rules in the constraint and WHERE comments")
    # a backslash would escape the closing quote in Spark SQL; a line break is written as its escape (codegen.one_line)
    lines.append('COMMENT "' + _one_line(comment).replace("\\", "\\\\").replace('"', "'") + '"')
    lines.append(f'TBLPROPERTIES ("{PROPERTY}"="' + s["owner"].replace("\\", "\\\\").replace('"', "'") + '")')
    lines.append("AS")
    lines.append(select_sql(view, s["silver_schema"], comments=True, silver_lakehouse=s.get("silver_lakehouse")))
    return "\n".join(lines)


def statements(s: dict) -> list[dict]:
    out = [{"name": v["name"], "sql": create_sql(v, s), "why": v["why"],
            "rules": [{"constraint": c["name"], "why": c["why"]} for c in v["constraints"]]
                     + [{"filter": f["name"], "why": f["why"]} for f in v.get("filters", [])]}           # n209: the join rules
           for v in all_views(s)]
    if s.get("sap_flow"):                                          # SR3: the SAP process flow, one row per order item
        out.append({"name": s["sap_flow"]["name"], "sql": flow_sql(s), "why": s["sap_flow"]["why"],
                    "rules": [{"flag": f["column"], "why": f["why"]} for f in s["sap_flow"]["flags"]]})
    return out


# ------------------------------------------------------------------ the notebook ---------------------------------

SETUP = '''SOURCE_SCHEMA = {source_schema}
# Written into every gold view as the table property krusgraph.gold: a table or view carrying another value (or none)
# belongs to someone else, and this notebook stops before touching it.
OWNER = {owner}
SOURCE_TABLES = {source_tables}
SILVER_TABLES = {silver_tables}
WRITES = {writes}


def q(*parts):
    return ".".join("`" + str(p).replace("`", "``") + "`" for p in parts if p)


def is_ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("krusgraph.gold") == OWNER


# Guards, before anything is created: every view goes to GOLD_SCHEMA, never onto a source or a silver table, never onto a
# table or view this notebook did not create; and the silver tables it reads exist (run the silver notebook first).
_protected = {{f"{{SOURCE_SCHEMA}}.{{t}}".lower() for t in SOURCE_TABLES}} | {{f"{{SILVER_SCHEMA}}.{{t}}".lower() for t in SOURCE_TABLES}}
for _v in WRITES:
    _target = f"{{GOLD_SCHEMA}}.{{_v}}".lower()
    if _target in _protected or GOLD_SCHEMA.lower() in (SOURCE_SCHEMA.lower(), SILVER_SCHEMA.lower()):
        raise ValueError(f"{{_target}} is a source or silver table; choose another GOLD_SCHEMA. Nothing was created.")
    if not is_ours_or_absent(q(GOLD_SCHEMA, _v)):
        raise ValueError(f"{{_target}} exists and was not created by this notebook (for {{OWNER}}); nothing was created. "
                         "Choose another GOLD_SCHEMA.")
_missing = [t for t in SILVER_TABLES if not spark.catalog.tableExists(q(SILVER_SCHEMA, t))]
if _missing:
    raise ValueError(f"silver tables missing in {{SILVER_SCHEMA}}: {{', '.join(_missing)}}. Run the silver notebook (create_silver_notebook) "
                     "first; nothing was created.")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(GOLD_SCHEMA)}}")
created = []'''


def cells(s: dict) -> list[tuple[str, str]]:
    src = s["source"]
    intro = (f"# Gold views for {src['item'] or 'the lakehouse'}.{src['schema']}\n\n"
             f"Generated by Krusgraph from the plan: {len(s['views'])} materialized lake view(s) in the schema `{s['gold_schema']}`, one "
             f"wide view per fact table over the silver tables in `{s['silver_schema']}`, joined over the safest many-to-one paths. "
             "Each view's constraint holds the fact table's key (ON MISMATCH DROP: the lineage view counts the dropped rows), and the "
             "WHERE of its SELECT holds the plan's relationships: a row whose reference finds nothing is left out, a NULL reference is "
             "kept; the pipeline's check compares the rows before and after. Each join key appears once, under the referencing "
             "column's name. Source and silver tables are only read; the notebook stops before touching a table it did not create. "
             "Schedule the refresh in the lakehouse: Manage materialized lake views -> Manage schedules.")
    if s.get("dimension_views"):                       # DPM1
        intro += (f"\n\nAnd {len(s['dimension_views'])} dimension view(s), one per dimension table with a key (one column, or the combined key column silver writes) "
                  f"({', '.join(v['fact'] for v in s['dimension_views'])}): the dimension side of the star schema the semantic "
                  "model reads from gold.")
    if s.get("entity_views"):                          # GOLD2
        intro += (f"\n\nNo fact table in this plan, so {len(s['entity_views'])} entity view(s) instead, one per table with a key "
                  f"({', '.join(v['fact'] for v in s['entity_views'])}): each table's own columns, nothing joined. "
                  + s["no_fact"]["words"])
    elif s.get("no_fact"):
        intro += "\n\n" + s["no_fact"]["words"]
    if (s.get("image_columns") or {}).get("said"):     # BIN2
        intro += "\n\n" + s["image_columns"]["said"]
    if s.get("true_totals"):                           # GOLDSUM1
        from .gold_totals import INTRO_NEW, INTRO_OLD
        intro = intro.replace(INTRO_OLD, INTRO_NEW) + "".join(f"\n\n{n}." for n in s["true_totals"].get("notes") or [])
    if s["personal_data"]["omitted"]:
        intro += ("\n\nLeft out because the column name looks like personal data: "
                  + ", ".join(f"{o['table']}.{o['column']} ({o['rule']})" for o in s["personal_data"]["omitted"])
                  + f". Generate again with {_privacy.PARAMETER}=true to include them.")
    params = (f"GOLD_SCHEMA = {_py_literal(s['gold_schema'])}     # where the gold views go; never the source or silver schema\n"
              f"SILVER_SCHEMA = {_py_literal(s['silver_schema'])}   # where create_silver_notebook wrote the silver tables")
    lh = s.get("silver_lakehouse")                     # SM6: the silver tables are in another lakehouse of this workspace
    if lh:
        params += f"\nSILVER_LAKEHOUSE = {_py_literal(lh)}   # the lakehouse of the silver tables; the gold views go to this notebook's"
    if s.get("change_list"):                           # LFD7: the add_column changes this notebook applies
        from .silver import notebook_list_params
        params += "\n" + notebook_list_params(s["change_list"], "gold.read_changes")
    reads = sorted({t for v in all_views(s) for t in v["tables"]} | set((s.get("sap_flow") or {}).get("tables", [])), key=str.lower)
    setup = SETUP.format(source_schema=_py_literal(s["source"]["schema"]), owner=_py_literal(s["owner"]),
                         source_tables=_py_literal(s["source"]["tables"]), silver_tables=_py_literal(reads),
                         writes=_py_literal([v["name"].split(".", 1)[1] for v in all_views(s)]
                                            + ([s["sap_flow"]["name"].split(".", 1)[1]] if s.get("sap_flow") else [])
                                            + [n for n, _ in (s.get("shared_customer") or {}).get("statements", [])]
                                            + [n for c in s.get("shared_concepts") or [] for n, _ in c["statements"]]
                                            + [n for n, _ in (s.get("document_links") or {}).get("statements", [])]
                                            + [n for n, _ in (s.get("cross_products") or {}).get("statements", [])]))
    if lh:
        intro += (f"\n\nThe silver tables are in the lakehouse `{lh}` of this workspace and are read by their three-part name "
                  f"`{lh}.{s['silver_schema']}.<table>`; the views are created in this notebook's default lakehouse.")
        setup = setup.replace("spark.catalog.tableExists(q(SILVER_SCHEMA, t))", "spark.catalog.tableExists(q(SILVER_LAKEHOUSE, SILVER_SCHEMA, t))")
    out = [("markdown", intro), ("parameters", params), ("code", setup)]
    flow = [s["sap_flow"]] if s.get("sap_flow") else []            # SR3: the SAP process flow, after the views
    for v in all_views(s) + flow:
        sql = create_sql(v, s) if v not in flow else flow_sql(s)
        # the schema names become the parameters' values at run time; the SQL is a plain (not f-) string with backslashes and
        # triple quotes escaped, so any table or column name survives as it is
        silver_at = f"{q(lh)}.{q(s['silver_schema'])}." if lh else f"{q(s['silver_schema'])}."
        body = sql.replace(f"{q(s['gold_schema'])}.", f"`{GOLD_TOKEN}`.").replace(silver_at, f"`{SILVER_TOKEN}`.")
        body = body.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
        name = v["name"].split(".", 1)[1]
        out.append(("code", "\n".join([_comment(f"---- {v['name']} ----"), *[_comment(f"{c['name']}: {c['why']}") for c in v.get("constraints", []) + v.get("filters", [])],
                                       f'spark.sql("""\n{body}\n""".replace("{GOLD_TOKEN}", GOLD_SCHEMA.replace("`", "``"))'
                                       + (f'.replace("{SILVER_TOKEN}", SILVER_LAKEHOUSE.replace("`", "``") + "`.`" + SILVER_SCHEMA.replace("`", "``")))'
                                          if lh else f'.replace("{SILVER_TOKEN}", SILVER_SCHEMA.replace("`", "``")))'),
                                       f"created.append({_py_literal(name)})"])))
    if s.get("shared_customer"):                       # MLC2: the customer shared across the systems, after the views
        out += shared_cells(s)
    for c in s.get("shared_concepts") or []:           # XL1: the product and the supplier shared across the systems
        out += concept_cells(s, c)
    if s.get("document_links"):                        # DL1: one bridge per accepted document link, last
        out += link_cells(s)
    if s.get("cross_products"):                        # XDP1: the two data products, after the shared customer and bridges
        out += product_cells(s)
    out.append(("code", "print(f\"{len(created)} gold view(s) in {GOLD_SCHEMA}: {', '.join(created)}\")\n"
                        "display(spark.sql(f\"SHOW MATERIALIZED LAKE VIEWS IN {q(GOLD_SCHEMA)}\"))"))
    return out


SHARED_CODE = r'''
def _gold_sql(sql):
    return sql.replace("{GOLD_TOKEN}", GOLD_SCHEMA.replace("`", "``"))


_owner = OWNER.replace("\\", "\\\\").replace("'", "\\'")
for _name, _sql in SHARED_STATEMENTS:
    spark.sql(_gold_sql(_sql))
    spark.sql(f"ALTER TABLE {q(GOLD_SCHEMA, _name)} SET TBLPROPERTIES ('krusgraph.gold' = '{_owner}')")
    created.append(_name)
_broken = []
for _label, _sql in SHARED_CHECKS:
    _n = int(spark.sql(_gold_sql(_sql)).collect()[0][0] or 0)
    if _n:
        _broken.append(f"{_label} ({_n})")
if _broken:
    raise ValueError("The shared customer breaks a rule: " + "; ".join(_broken))
print(f"Shared customer: {len(SHARED_STATEMENTS)} table(s) in {GOLD_SCHEMA}, every check 0")
'''.replace("{GOLD_TOKEN}", GOLD_TOKEN)


def shared_cells(s: dict) -> list[tuple[str, str]]:
    """MLC2: the cells that build the shared customer (cross_match.build_spec) as Delta tables in the gold schema, after
    the views: the crosswalk, the dimension and the re-keyed order tables, each marked as this notebook's (the guard in
    the setup cell checked their names before anything was created), then the checks; a count above 0 fails the run."""
    sc = s["shared_customer"]
    gq = q(s["gold_schema"]) + "."

    def tok(sql: str) -> str:
        return sql.replace(gq, f"`{GOLD_TOKEN}`.")
    names = sc.get("names") or {}
    md = (f"## The customer shared across {_and([names.get(x, x) for x in sc['systems']])}\n\n"
          f"Built from the links you accepted only ({len(sc['links'])}): `xref_customer` (one row per customer row of each "
          "system, its `source_system` and the shared `customer_key`), `dim_customer` (one row per customer) and each "
          "system's order headers and lines with `customer_key`. A row that matches several rows is never joined. "
          f"{sc['survivorship']['line']} The last cell fails the run when a check counts anything.")
    for w in sc.get("never_joined") or []:
        md += f"\n\n- {w}"
    consts = ("SHARED_STATEMENTS = " + _py_literal([[n, tok(x)] for n, x in sc["statements"]]) + "\n"
              + "SHARED_CHECKS = " + _py_literal([[label, tok(x)] for label, x in sc["checks"]]))
    return [("markdown", md), ("code", consts + "\n" + SHARED_CODE)]


def concept_cells(s: dict, c: dict) -> list[tuple[str, str]]:
    """XL1: the cells that build a shared product or supplier (cross_match.build_spec with its concept): the crosswalk
    and the dimension, each marked as this notebook's, then the checks, by the shared customer's code with the
    concept's words; a count above 0 fails the run."""
    gq = q(s["gold_schema"]) + "."
    w = c["concept"]

    def tok(sql: str) -> str:
        return sql.replace(gq, f"`{GOLD_TOKEN}`.")
    names = c.get("names") or {}
    md = (f"## The {w} shared across {_and([names.get(x, x) for x in c['systems']])}\n\n"
          f"Built from the links you accepted only ({len(c['links'])}): `xref_{w}` (one row per {w} row of each system, "
          f"its `source_system` and the shared `{w}_key`) and `dim_{w}` (one row per {w}). A row that matches several rows "
          f"is never joined. {c['survivorship']['line']} The last cell fails the run when a check counts anything.")
    for x in c.get("never_joined") or []:
        md += f"\n\n- {x}"
    consts = ("SHARED_STATEMENTS = " + _py_literal([[n, tok(x)] for n, x in c["statements"]]) + "\n"
              + "SHARED_CHECKS = " + _py_literal([[label, tok(x)] for label, x in c["checks"]]))
    code = SHARED_CODE.replace("The shared customer breaks", f"The shared {w} breaks").replace("Shared customer:", f"Shared {w}:")
    return [("markdown", md), ("code", consts + "\n" + code)]


LINK_CODE = r'''
_owner = OWNER.replace("\\", "\\\\").replace("'", "\\'")
for _name, _sql in LINK_STATEMENTS:
    spark.sql(_sql.replace("{GOLD_TOKEN}", GOLD_SCHEMA.replace("`", "``")))
    spark.sql(f"ALTER TABLE {q(GOLD_SCHEMA, _name)} SET TBLPROPERTIES ('krusgraph.gold' = '{_owner}')")
    created.append(_name)
_broken = []
for _label, _sql in LINK_CHECKS:
    _n = int(spark.sql(_sql.replace("{GOLD_TOKEN}", GOLD_SCHEMA.replace("`", "``"))).collect()[0][0] or 0)
    if _n:
        _broken.append(f"{_label} ({_n})")
if _broken:
    raise ValueError("A document link breaks a rule: " + "; ".join(_broken))
print(f"Document links: {len(LINK_STATEMENTS)} bridge table(s) in {GOLD_SCHEMA}, every check 0")
'''.replace("{GOLD_TOKEN}", GOLD_TOKEN)


def link_cells(s: dict) -> list[tuple[str, str]]:
    """DL1: the cells that build the accepted document links' bridges (document_links.build_spec) as Delta tables in the
    gold schema, each marked as this notebook's, then the checks; a count above 0 fails the run. A bridge holds keys and
    names only, never an amount."""
    dl = s["document_links"]
    gq = q(s["gold_schema"]) + "."

    def tok(sql: str) -> str:
        return sql.replace(gq, f"`{GOLD_TOKEN}`.")
    md = (f"## Document links\n\nBuilt from the document links you accepted only ({len(dl['links'])}): "
          + ", ".join(f"`{t}`" for t in dl["tables"]) + ". One row per pair of documents, the keys of each side, the rule "
          "and the column names; a document that finds more than one document is left out. No amount is in a bridge: "
          "measures stay on their own fact. " + dl["model"]["line"] + " The last cell fails the run when a check counts "
          "anything.")
    consts = ("LINK_STATEMENTS = " + _py_literal([[n, tok(x)] for n, x in dl["statements"]]) + "\n"
              + "LINK_CHECKS = " + _py_literal([[label, tok(x)] for label, x in dl["checks"]]))
    return [("markdown", md), ("code", consts + "\n" + LINK_CODE)]


PRODUCT_CODE = r'''
_owner = OWNER.replace("\\", "\\\\").replace("'", "\\'")
for _name, _sql in PRODUCT_STATEMENTS:
    spark.sql(_sql.replace("{GOLD_TOKEN}", GOLD_SCHEMA.replace("`", "``")))
    spark.sql(f"ALTER TABLE {q(GOLD_SCHEMA, _name)} SET TBLPROPERTIES ('krusgraph.gold' = '{_owner}')")
    created.append(_name)
_broken = []
for _label, _sql in PRODUCT_CHECKS:
    _n = int(spark.sql(_sql.replace("{GOLD_TOKEN}", GOLD_SCHEMA.replace("`", "``"))).collect()[0][0] or 0)
    if _n:
        _broken.append(f"{_label} ({_n})")
if _broken:
    raise ValueError("A data product across systems breaks a rule: " + "; ".join(_broken))
print(f"Data products across systems: {len(PRODUCT_STATEMENTS)} table(s) in {GOLD_SCHEMA}, every check 0")
'''.replace("{GOLD_TOKEN}", GOLD_TOKEN)


def product_cells(s: dict) -> list[tuple[str, str]]:
    """XDP1: the cells that build the two data products across systems (cross_products.build_spec) as Delta tables in
    the gold schema, from the re-keyed tables and the bridges only, each marked as this notebook's, then the checks; a
    count above 0 fails the run."""
    from . import cross_products as _xp
    xp = s["cross_products"]
    gq = q(s["gold_schema"]) + "."

    def tok(sql: str) -> str:
        return sql.replace(gq, f"`{GOLD_TOKEN}`.")
    md = (f"## Data products across systems\n\n{_xp.PRODUCT_360}: `customer_360`; {_xp.PRODUCT_Q2C}: "
          + ", ".join(f"`{t}`" for t in xp["tables"] if t != _xp.C360) + ". Built from the re-keyed tables of the shared "
          "customer and the bridges of the accepted document links only; source tables are only read. "
          + _xp.NOT_ADDED + " A document's `row_link` is filled only where an accepted bridge reaches it; every other "
          "comparison between stages is by customer and period only. The last cell fails the run when a check counts "
          "anything.")
    consts = ("PRODUCT_STATEMENTS = " + _py_literal([[n, tok(x)] for n, x in xp["statements"]]) + "\n"
              + "PRODUCT_CHECKS = " + _py_literal([[label, tok(x)] for label, x in xp["checks"]]))
    return [("markdown", md), ("code", consts + "\n" + PRODUCT_CODE)]


def _and(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def notebook_source(s: dict) -> str:
    src = s["source"]
    meta = _nb.notebook_metadata(src["workspace_id"], src["item_id"], src["item"]) if src["item_id"] else _nb.notebook_metadata()
    return _nb.fabric_source(cells(s), meta)


def written(s: dict) -> list[str]:
    """Every name the notebook creates, lower case, schema-qualified: the test that no target is a source or silver table."""
    return [v["name"].lower() for v in all_views(s)] + ([s["sap_flow"]["name"].lower()] if s.get("sap_flow") else []) + [f"{s['gold_schema']}.{n}".lower()
                                                        for n, _ in (s.get("shared_customer") or {}).get("statements", [])
                                                        + [x for c in s.get("shared_concepts") or [] for x in c["statements"]]
                                                        + (s.get("document_links") or {}).get("statements", [])
                                                        + (s.get("cross_products") or {}).get("statements", [])]


def run_select(view: dict, s: dict, execute, quote=q) -> list[dict]:
    """The view's SELECT with its constraints applied as DROP does (rows that break one are left out), through
    `execute(sql) -> rows as dicts`. What a local engine can check: the SQL parses, every column exists, the rules hold."""
    where = " AND ".join(f"({c['check']})" for c in view["constraints"]) or "1 = 1"
    if quote is not q:
        where = re.sub(r"`([^`]*)`", lambda m: quote(m.group(1)), where)
    return execute(f"SELECT * FROM (\n{select_sql(view, s['silver_schema'], quote)}\n) AS v WHERE {where}")
