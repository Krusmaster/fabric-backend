"""Round FIX1 (22 December 2026): guided fixes in /app for three issue classes the caretaker finds and could not act on
(issue_catalogue.py): `duplicate_keys`, `sums_mismatch` (doubled totals) and `orphan_spike`. docs/PIPELINE-CARE.md,
"Guided fixes".

The product's rule holds here as everywhere: the rules propose, counts decide, and every write comes after a dry run
and a confirm. No AI model. Every read and write is made with the signed-in person's own on-behalf-of tokens (the
caretaker's, guided_care.py), through the paths Krusgraph already has: the health table the pipeline's check writes
(workload_api.run_health), validate_plan's key count (evidence.key_sql and key_verdict, on the source's SQL analytics
endpoint), Get and Update Item Definition for the notebooks (as Undo in the Lifecycle view writes them) and for the
semantic model (TMDL, as create_semantic_model's update and apply_change write it). No new permission is asked for.

Per class, from the health check's latest run (the caretaker's report), at most MAX_FIXES cards:

  duplicate_keys  the key of a silver table does not hold (the health row: rows that share a key value or have none).
                  The card shows counts only, never a key value: the health row's count and, in the dry run, how many key
                  values the source repeats how often (a GROUP BY of counts; no value is selected). Two fixes:
                  - other_key   "Count another key": the person picks columns of the table; validate_plan's own key check
                                counts them against the rows. Reads only; using that key is a decision in the review.
                  - dedup_step  "Add a de-duplication step to silver": the silver notebook as Fabric has it now, with one
                                marked step in the table's cell (drop_null_keys and keep_latest, the notebook's own helpers):
                                of rows that share the key one stays (the latest by a column the person names, else by a
                                content hash, so a re-run keeps the same row), the others go to the quarantine table. The
                                dry run is the diff of the notebook definition; Update Item Definition writes it after the
                                confirm.
  sums_mismatch   a gold view's join changes the sums of its fact table (the existing doubled-totals check: the health
                  row join_sums, with join_rows beside it). The card names the view, its fact table and each join by name
                  with its rule, as gold_views_draft built it, and marks the joins whose target's key the same run found
                  not unique (where rows repeat). One fix:
                  - model_relationship  the semantic model's relationships between those tables, read from its TMDL, and
                                the change the rules propose for each one, decided by a count of the target's key now:
                                both directions -> one direction; the one side listed first -> swapped; a "one" side whose
                                key is not unique -> many-to-many filtering one way; a "many" side whose key holds -> one.
                                The dry run is the TMDL diff; Update Item Definition writes it after the confirm. A model
                                whose relationships are already many-to-one and one way gets no change: then the doubling is
                                in the gold view, and the card says so.
  orphan_spike    many more rows than in the previous run point at nothing (the health row orphans, or a quarantine row
                  of a reference rule). One fix:
                  - quarantine  "Quarantine the orphan rows in silver": one marked check_reference step in the table's cell
                                of the silver notebook, so rows whose reference finds no parent row leave silver (and with it
                                the gold views and the model) and are kept in the quarantine table with the reason. No row
                                is deleted: the source is only read, and the quarantine table holds each row. When silver
                                already quarantines that reference, the dry run says so and offers nothing to write.

A writing fix's dry run gives a token: a digest of the product, the fix, the option and its arguments, the item's id and
the definition before and after. The confirm sends the token and the item's name back; the dry run is made again and
must give the same token (the item unchanged since), else nothing is written. Then exactly that definition is written,
once, and the Lifecycle record (lifecycle.py, in the lakehouse of the health table, else this session) gets an entry of
kind "fix" with the two versions, which Undo writes back after its own dry run and confirm. Without the permission to
write the item (Notebook.ReadWrite.All or SemanticModel.ReadWrite.All, or Item.ReadWrite.All) the dry run is shown and
says so, without a token. A later "Update the build in place" rebuilds the notebooks from the plan, without a marked
step: the card says how to keep it (a key in the review, a link the plan checks).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import time

from . import linear_text as _lt

CLASSES = ("duplicate_keys", "sums_mismatch", "orphan_spike")
OPTIONS = {"duplicate_keys": ("other_key", "dedup_step"), "sums_mismatch": ("model_relationship",),
           "orphan_spike": ("quarantine",)}
WRITING = ("dedup_step", "model_relationship", "quarantine")
LABEL = {"other_key": "Count another key", "dedup_step": "Add a de-duplication step to silver",
         "model_relationship": "Change the relationship in the semantic model",
         "quarantine": "Quarantine the orphan rows in silver"}
TITLE = {"duplicate_keys": "Duplicate keys", "sums_mismatch": "Doubled totals", "orphan_spike": "Orphan rows"}
MAX_FIXES = 3
MAX_KEY_COLUMNS = 6
MAX_REPEATS = 8                   # rows of "how many key values repeat how often"
MAX_RELATIONSHIPS = 4             # model relationships changed by one fix
FIX_TTL = 900
MARK = "# FIX1"
RECORD = "Recorded in the Lifecycle record with the version before, so Undo can write it back."
NOTHING = "This is the dry run: nothing is written until you confirm."
KEEP_IT = {"dedup_step": "A later Update the build in place rebuilds silver from the plan without this step; set the key in "
                         "the review (Start, then Decide) to keep it.",
           "quarantine": "A later Update the build in place rebuilds silver from the plan; the plan's own check of this "
                         "link quarantines these rows there too."}
_COL = re.compile(r"^[^\x00-\x1f\[\]`\"]{1,128}$")


def _h(*parts) -> str:
    return hashlib.sha256(json.dumps([str(x) for x in parts]).encode()).hexdigest()


def _care():
    from . import guided_care
    return guided_care


def _plan(p: dict):
    from .studio_state import plan_of_review
    return plan_of_review(p["review"])


def _table_of(obj: str) -> str:
    """'silver.sap_vbak' -> 'sap_vbak'; 'silver.sap_vbap.MANDT+VBELN' -> 'sap_vbap'."""
    parts = str(obj or "").split(".")
    return parts[1] if len(parts) > 1 else parts[0]


def _and(names) -> str:
    names = [str(n) for n in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


def _plural(n, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# ------------------------------------------------------------------ the cards (in the report; reads nothing more) ----

def cards(p: dict, sig: dict) -> list[dict]:
    """The guided fixes for this report: the health check's findings looked up in the issue catalogue, the three classes
    here, each a card with its counts and options. Kept on the product for the dry runs. Pure: reads nothing."""
    from . import issue_catalogue as IC
    rows = sig.get("health_findings") or []
    keep: dict = {}
    out: list[dict] = []
    if rows:
        plan = _plan(p)
        for issue in IC.from_health(rows)["issues"]:
            if issue["class"] not in CLASSES or len(out) >= MAX_FIXES:
                continue
            card = _card(issue, plan, rows, p)
            if card is None:
                continue
            fid = "fx-" + _h(issue["class"], issue["object"], (issue.get("evidence") or {}).get("rule"))[:12]
            if fid in keep:
                continue
            card["id"] = fid
            keep[fid] = {"issue": issue, "card": card}
            out.append(card)
    p["fixes"] = keep
    return out


def _card(issue: dict, plan, rows: list[dict], p: dict) -> dict | None:
    ev = issue.get("evidence") or {}
    base = {"class": issue["class"], "title": TITLE[issue["class"]], "object": issue["object"], "severity": issue["severity"],
            "counts": {k: ev.get(k) for k in ("count", "baseline") if ev.get(k) is not None},
            "source": "from the health check's latest run", "policy": issue.get("policy")}
    if issue["class"] == "duplicate_keys":
        return _key_card(base, ev, plan)
    if issue["class"] == "sums_mismatch":
        return _sums_card(base, plan, rows, p)
    return _orphan_card(base, ev, plan)


def _key_card(base: dict, ev: dict, plan) -> dict:
    t = _table_of(base["object"])
    key = list((plan.keys.get(t) or ([], None))[0])
    cols = plan.schema[t].column_names if t in {x.name for x in plan.schema} else []
    n = ev.get("count")
    lines = [f"The key of {t}" + (f" ({' + '.join(key)})" if key else "") + " does not hold in silver: "
             + (f"{_plural(int(n), 'row')} share a key value or have none" if isinstance(n, int) else "rows share a key value")
             + " (from the health check's latest run). Counts only: no key value is shown."]
    opts = [{"option": "other_key", "label": LABEL["other_key"], "writes": False, "columns": cols[:200],
             "why": "Counts the columns you pick against the rows, with validate_plan's key check. Reads only."}]
    if key:
        from .silver import _order_column
        winner, why = _order_column(plan.schema[t], None)
        opts.append({"option": "dedup_step", "label": LABEL["dedup_step"], "writes": True, "winner": winner,
                     "winner_why": why or "no column is named like a change time: the kept row is chosen by a content hash",
                     "columns": cols[:200],
                     "why": f"Keeps one row per {' + '.join(key)} in silver and puts the others in the quarantine table. "
                            "Which row wins is your decision: the latest by a column you name, else a content hash."})
    return {**base, "table": t, "key": key, "lines": lines, "options": opts}


def _gold_view(plan, view: str) -> dict | None:
    from . import gold
    try:
        spec = gold.spec(plan, {"schema": plan.schema.schema, "item_name": "", "item_id": "", "workspace_id": ""})
    except Exception:                                           # noqa: BLE001 — a plan gold cannot draft has no view to name
        return None
    name = str(view).split(".", 1)[-1].lower()
    return next((v for v in gold.all_views(spec) if v["name"].split(".", 1)[-1].lower() == name), None)


def _repeating(rows: list[dict]) -> set[str]:
    """Tables whose key the same health run found not unique (a key row that failed or warned)."""
    return {_table_of(r.get("object")).lower() for r in rows if r.get("check") == "key" and r.get("status") in ("fail", "warn")}


def _sums_card(base: dict, plan, rows: list[dict], p: dict) -> dict:
    view = _gold_view(plan, base["object"])
    rows_off = next((r.get("count") for r in rows if r.get("check") == "join_rows" and r.get("object") == base["object"]), None)
    lines = [f"{base['object']}: {_plural(int(base['counts'].get('count') or 0), 'amount')} differ after the view's joins from "
             "the fact table's sums (the doubled-totals check, from the health check's latest run)"
             + (f"; the rows differ by {rows_off}" if isinstance(rows_off, int) and rows_off else "") + ". Only pass or fail is "
             "recorded, never a sum."]
    joins, fans = [], []
    if view is None:
        lines.append("The plan has no gold view of that name, so its joins cannot be named here.")
    else:
        rep = _repeating(rows)
        for j in view["joins"]:
            on = " and ".join(f"{j['from']}.{a} = {j['to']}.{b}" for a, b in zip(j["source_cols"], j["target_cols"]))
            fan = j["to"].lower() in rep
            joins.append({"from": j["from"], "to": j["to"], "on": on, "rule": j["rule"], "repeats": fan})
            if fan:
                fans.append(j)
        lines.append(f"{view['name']} reads {view['fact']} and joins {_plural(len(joins), 'table')} over many-to-one paths "
                     "(gold_views_draft, the join_path rules).")
        if fans:
            lines.append("Where rows repeat: " + "; ".join(
                f"{j['from']} → {j['to']} (rule {j['rule']}): the same run found {j['to']}'s key not unique, so one {j['from']} "
                f"row meets several {j['to']} rows and its amounts are counted again" for j in fans) + ".")
        else:
            lines.append("No join's target key failed in the same run, so the checks name no join that fans out; each join "
                         "is listed below.")
    opts = []
    if _care()._latest(p, "SemanticModel", "semantic_model"):
        opts.append({"option": "model_relationship", "label": LABEL["model_relationship"], "writes": True,
                     "why": "Reads the model's relationships between these tables and proposes, by rules decided by a count "
                            "of each target's key now, the cardinality and direction that do not repeat amounts. A TMDL "
                            "diff first."})
    else:
        lines.append("This data product has no semantic model, so there is no relationship to change here.")
    return {**base, "view": (view or {}).get("name") or base["object"], "fact": (view or {}).get("fact"), "joins": joins,
            "lines": lines, "options": opts}


def _rel_of(plan, table: str, cols: list[str] | None, rule: str | None):
    rels = [r for r in plan.relationships if r.source == table]
    if cols:
        low = [c.lower() for c in cols]
        rels = [r for r in rels if [c.lower() for c in r.source_cols] == low]
    elif rule:
        rels = [r for r in rels if str(r.rule) == str(rule) or str(rule).startswith(str(r.rule))]
    return rels[0] if len(rels) == 1 else None


def _orphan_card(base: dict, ev: dict, plan) -> dict:
    obj = base["object"]
    t = _table_of(obj)
    parts = obj.split(".")
    cols = parts[2].split("+") if len(parts) > 2 and ev.get("check") == "orphans" else None
    rel = _rel_of(plan, t, cols, ev.get("rule"))
    n, was = ev.get("count"), ev.get("baseline")
    where = "left in silver" if ev.get("check") == "orphans" else "in the quarantine table"
    what = (f"{t}.{'+'.join(rel.source_cols)} → {rel.target}.{'+'.join(rel.target_cols)}" if rel else f"a reference of {t}")
    lines = [f"{_plural(int(n or 0), 'row')} of {t} point at no row ({what}, rule {ev.get('rule')}), {where}; the previous run "
             f"had {was} (from the health check's latest run). Counts only: no row is shown."]
    opts = []
    if rel is not None and rel.target != t:
        opts.append({"option": "quarantine", "label": LABEL["quarantine"], "writes": True,
                     "why": "One marked step in the silver notebook: these rows leave silver (and so the gold views and the "
                            "model) and are kept in the quarantine table with the reason. No row is deleted; Undo removes "
                            "the step."})
    elif rel is None:
        lines.append("The health row does not name one reference of the plan, so no step can be proposed for it.")
    else:
        lines.append("The table points at itself; that check runs in a loop of its own and is not changed here.")
    return {**base, "table": t, "relationship": ({"source": rel.source, "columns": list(rel.source_cols), "target": rel.target,
                                                  "target_columns": list(rel.target_cols), "rule": rel.rule} if rel else None),
            "lines": lines, "options": opts}


# ------------------------------------------------------------------ reading the counts (validate_plan's SQL) ---------

def _counts_now(tokens, p: dict, table: str, key: list[str]) -> dict:
    """validate_plan's key check on the source now, and how many key values repeat how often. Counts only: the SQL
    selects COUNT(*) per group, never a key column."""
    from . import evidence as E, server
    from .dialects import TSQL
    c = p["c"]
    with server.workload_tokens(tokens):
        _s, execute = server._connected(c["workspace"], c["source"], c["schema"], None)
    try:
        got = list(execute(E.key_sql(c["schema"], table, key)))[0]
        n, nulls, distinct = (int(got.get(k) or 0) for k in ("n", "nulls", "distinct_keys"))
        q = TSQL.quote
        cs = ", ".join(q(x) for x in key)
        not_null = " AND ".join(f"{q(x)} IS NOT NULL" for x in key)
        rep = list(execute(f"SELECT d.n AS times, {TSQL.count}(*) AS key_values FROM (SELECT {TSQL.count}(*) AS n FROM "
                           f"{TSQL.table(c['schema'], table)} WHERE {not_null} GROUP BY {cs} HAVING {TSQL.count}(*) > 1) AS d "
                           "GROUP BY d.n ORDER BY d.n"))
    finally:
        getattr(execute, "close", lambda: None)()
    repeats = [{"times": int(r.get("times") or 0), "key_values": int(r.get("key_values") or 0)} for r in rep]
    extra = sum((x["times"] - 1) * x["key_values"] for x in repeats)
    return {"rows": n, "nulls": nulls, "distinct": distinct, "verdict": E.key_verdict(n, nulls, distinct),
            "holds": n > 0 and nulls == 0 and distinct == n, "repeats": repeats[:MAX_REPEATS],
            "to_quarantine": extra + nulls}


def _count_lines(table: str, key: list[str], k: dict) -> list[str]:
    out = [f"{table} ({' + '.join(key)}) in the source now: {_plural(k['rows'], 'row')}, {_plural(k['distinct'], 'distinct key value')}, "
           f"{k['nulls']} with no key: {k['verdict']} (validate_plan's key check)."]
    out += [f"{_plural(x['key_values'], 'key value')} {'appears' if x['key_values'] == 1 else 'appear'} {x['times']} times."
            for x in k["repeats"]]
    return out


def recount(tokens, sid: str, pid, fid, columns) -> dict:
    """duplicate_keys, "Count another key": the columns the person picked, counted with validate_plan's key check.
    Reads only."""
    p, fx, err = _fix(sid, pid, fid, "other_key")
    if err:
        return err
    card = fx["card"]
    cols = [str(x) for x in columns] if isinstance(columns, list) else []
    known = {c.lower(): c for c in card["options"][0]["columns"]}
    if not cols or len(cols) > MAX_KEY_COLUMNS or any(c.lower() not in known for c in cols):
        return {"error": f"Pick 1 to {MAX_KEY_COLUMNS} columns of {card['table']}.", "kind": "bad_request"}
    cols = [known[c.lower()] for c in cols]
    k = _counts_now(tokens, p, card["table"], cols)
    lines = _count_lines(card["table"], cols, k)
    lines.append(("It holds: to use it, set it as the key of " + card["table"] + " in the review (Start, then Decide); the "
                  "next Update the build in place builds silver on it.") if k["holds"] else
                 "It does not hold either. Pick other columns, or add the de-duplication step.")
    _care().log("fix_recount", columns=len(cols), holds=k["holds"])
    return {"stage": "fix_counts", "who": "thinker", "title": _care().CHECKED_BY, "fix": fid, "table": card["table"],
            "columns": cols, "counts": {x: k[x] for x in ("rows", "nulls", "distinct", "holds", "repeats")}, "lines": lines,
            "note": _care().NOTHING_DONE}


# ------------------------------------------------------------------ the notebook steps ---------------------------

def _nb_diff(name: str, old: str, new: str, a: str = "in Fabric now", b: str = "with this fix") -> dict:
    """One notebook's code against another version, as the Lifecycle view draws it (lifecycle.diff, markers left out)."""
    from . import lifecycle as L
    return L.diff(name, old, new, a, b)


def _cell(lines: list[str], table: str) -> tuple[int, int] | None:
    head = next((i for i, x in enumerate(lines) if x.startswith(f"# ---- {table} -> ")), None)
    if head is None:
        return None
    end = next((i for i in range(head + 1, len(lines)) if lines[i].startswith(("# METADATA ***", "# CELL ***", "# MARKDOWN ***",
                                                                                 "# PARAMETERS CELL ***"))), len(lines))
    return head, end


def _silver_notebook(tokens, p: dict, table: str) -> tuple[dict | None, str]:
    """The product's notebook that holds `table`'s silver cell, as Fabric has it now: {name, content, item_id,
    workspace}, or None and why."""
    from . import server
    nbs = [c for c in p["created"] if c.get("type") == "Notebook" and c.get("output") in ("silver_notebook", "pipeline")]
    by_ws: dict = {}
    for c in nbs:
        by_ws.setdefault(str(c.get("workspace") or ""), [])
        if c.get("name") not in by_ws[str(c.get("workspace") or "")]:
            by_ws[str(c.get("workspace") or "")].append(c.get("name"))
    if not by_ws:
        return None, "This data product has no silver notebook, so there is no step to add."
    with server.workload_tokens(tokens):
        for ws, names in by_ws.items():
            for name, x in _care()._notebooks_now(ws, names).items():
                if x and f"\n# ---- {table} -> " in "\n" + x["content"] and "def write_silver(" in x["content"]:
                    return {"name": name, **x}, ""
    return None, f"No silver notebook of this data product in Fabric has a cell for {table} now."


def dedup_after(text: str, table: str, key: list[str], rule: str, winner: str | None) -> tuple[str | None, str]:
    """The silver notebook with the de-duplication step in `table`'s cell: (new text, "") or (None, why not)."""
    from .silver import _py
    lines = text.split("\n")
    span = _cell(lines, table)
    if span is None:
        return None, f"The notebook has no cell for {table}."
    if "def keep_latest(" not in text or "def drop_null_keys(" not in text:
        return None, "The notebook lacks the helpers keep_latest and drop_null_keys (an earlier version of Krusgraph)."
    head, end = span
    cell = lines[head:end]
    if any(x.startswith(("df = keep_latest(df, ", "df = keep_one_per_key(df, ")) for x in cell):
        return None, (f"The silver cell of {table} already keeps one row per key; the duplicates the check counts are on "
                      "another key. Count another key instead.")
    label = f"{rule} (FIX1)"
    step = [f"{MARK} (the caretaker's guided fix for duplicate_keys, confirmed in /app): rows without a key go to quarantine, "
            "and of rows that share",
            f"# {' + '.join(key)} one stays: " + (f"the latest by {winner}" if winner else "chosen by a content hash, so a re-run "
                                                     "keeps the same row") + "; the others go to quarantine. Undo removes this step.",
            f"df = drop_null_keys(df, {_py(key)}, {_py(table)}, {_py(label)})",
            f"df = keep_latest(df, {_py(key)}, {_py(winner)}, {_py(table)}, {_py(label)})"]
    at = next((i for i in range(head, end) if lines[i].startswith(f"not_checked_keys[{_py(table)}] = ")), None)
    if at is not None:
        lines[at:at + 1] = step
    else:
        at = next((i for i in range(head, end) if lines[i].startswith(f"read_counts[{_py(table)}] = ")), None)
        if at is None:
            return None, f"The cell of {table} does not read its table the way Krusgraph writes it."
        lines[at + 1:at + 1] = step
    return "\n".join(lines), ""


def quarantine_after(text: str, rel, blank: dict) -> tuple[str | None, str]:
    """The silver notebook with a check_reference step for one relationship in its table's cell, or (None, why not)."""
    from .silver import _py
    t, cols, parent, pcols = rel.source, list(rel.source_cols), rel.target, list(rel.target_cols)
    lines = text.split("\n")
    span = _cell(lines, t)
    if span is None:
        return None, f"The notebook has no cell for {t}."
    if "def check_reference(" not in text:
        return None, "The notebook lacks the helper check_reference (an earlier version of Krusgraph)."
    head, end = span
    cell = "\n".join(lines[head:end])
    if f"_reference(df, {_py(cols)}, " in cell and f", {_py(pcols)}, {_py(t)}, " in cell:
        return None, (f"Silver already quarantines the rows of {t} whose {', '.join(cols)} finds no row in {parent}: the count "
                      "is the rows it put aside in this run. Nothing to add; look at where the new rows come from in the source.")
    at = next((i for i in range(head, end) if lines[i].startswith(f"silver[{_py(t)}] = write_silver(df, ")), None)
    if at is None:
        return None, f"The cell of {t} does not write its table the way Krusgraph writes it."
    earlier = any(x.startswith(f"# ---- {parent} -> ") for x in lines[:head])
    parent_df = f"silver[{_py(parent)}]" if earlier else f"spark.read.table(source({_py(parent)}))"
    on = " and ".join(f"{t}.{a} = {parent}.{b}" for a, b in zip(cols, pcols))
    reason = f"{', '.join(cols)} has no row in {parent} ({on})"
    kw = ""
    if blank.get("blank"):
        kw = f", blank={_py(blank['blank'])}" + (f", initial={_py(blank['initial'])}" if blank.get("initial") else "")
    step = [f"{MARK} (the caretaker's guided fix for orphan_spike, confirmed in /app): rows whose {on} finds no row go to "
            "quarantine with the reason;",
            "# a NULL reference stays. No row is deleted: the source is only read. Undo removes this step.",
            f"df = check_reference(df, {_py(cols)}, {parent_df}, {_py(pcols)}, {_py(t)}, {_py(str(rel.rule) + ' (FIX1)')}, "
            f"{_py(reason)}{kw})"]
    lines[at:at] = step
    return "\n".join(lines), ""


# ------------------------------------------------------------------ the semantic model's relationships ----------

def _model(tokens, p: dict) -> tuple[dict | None, str]:
    """The product's semantic model as Fabric has it now: {name, item_id, workspace, parts} (TMDL), or None and why."""
    from . import server
    m = _care()._latest(p, "SemanticModel", "semantic_model")
    if m is None:
        return None, "This data product has no semantic model."
    ws = m.get("workspace") or (p.get("target") or {}).get("workspace_id") or p["c"]["workspace"]
    with server.workload_tokens(tokens):
        headers = server._headers(None)
        listed = next((i for i in server._workspace_items(ws, headers) if str(i.get("id") or "").lower() == str(m["id"]).lower()), None)
        if listed is None:
            return None, f"{m['name']} is not in its workspace any more."
        parts = server._item_definition_parts(ws, "semanticModels", m["id"], headers, "TMDL")
    return {"name": str(listed.get("displayName") or m["name"]), "item_id": str(m["id"]), "workspace": ws, "parts": parts}, ""


# SEC4a: the name and the value are trimmed by linear_text.trimmed_rest (the same results as ^relationship\s+(.+?)\s*$
# and ^\t([A-Za-z]+):\s*(.*?)\s*$, in linear time).
_PROPLINE = re.compile(r"^\t([A-Za-z]+):(.*)$")


def relationships(text: str) -> list[dict]:
    """The relationship blocks of a TMDL file: {name, start, end, props: {prop: (line, value)}}."""
    lines = text.split("\n")
    out = []
    for i, x in enumerate(lines):
        name = _lt.trimmed_rest(x[12:], True) if x.startswith("relationship") else None
        if name is None:
            continue
        end = next((j for j in range(i + 1, len(lines)) if lines[j] and not lines[j].startswith(("\t", " "))), len(lines))
        props = {}
        for j in range(i + 1, end):
            pm = _PROPLINE.match(lines[j])
            if pm:
                props[pm.group(1)] = (j, _lt.trimmed_rest(pm.group(2), False))
        out.append({"name": name, "start": i, "end": end, "props": props})
    return out


def _table_of_ref(ref: str) -> str:
    from .model_compare import split_column_ref
    return split_column_ref(ref)[0] or ""


def _others_on(rels: list[dict], dimension: str, fact: str) -> list[str]:
    """MEET1: the tables besides `fact` with an active many-to-one relationship to `dimension`, both in lower case."""
    out = set()
    for r in rels:
        pr = r["props"]
        if "fromColumn" not in pr or "toColumn" not in pr or (pr.get("isActive") or (None, "true"))[1].lower() == "false":
            continue
        a, b = _table_of_ref(pr["fromColumn"][1]).lower(), _table_of_ref(pr["toColumn"][1]).lower()
        if b == dimension and (pr.get("fromCardinality") or (None, "many"))[1].lower() == "many":
            out.add(a)
    return sorted(out - {dimension, fact})


def model_changes(text: str, joins: list[dict], unique: dict) -> tuple[str, list[dict]]:
    """The TMDL file with the rules' changes to the relationships between the joined tables, and what each change is.
    `unique` is {table (lower): True/False/None}: whether its key holds in the rows now (None: not counted).

    By rules, per relationship between a join's two tables:
      both directions                        -> crossFilteringBehavior: oneDirection
      the join's target listed as "from"     -> fromColumn and toColumn swapped (the many side first)
      target key not unique, "one" side      -> toCardinality: many, crossFilteringBehavior: oneDirection
      target key unique, "many" side         -> toCardinality: one"""
    lines = text.split("\n")
    pairs = {(j["from"].lower(), j["to"].lower()) for j in joins}
    changed: list[dict] = []
    edits: dict[int, str] = {}
    inserts: dict[int, list[str]] = {}
    rels = relationships(text)
    for r in rels:
        if len(changed) >= MAX_RELATIONSHIPS:
            break
        pr = r["props"]
        if "fromColumn" not in pr or "toColumn" not in pr:
            continue
        a, b = _table_of_ref(pr["fromColumn"][1]).lower(), _table_of_ref(pr["toColumn"][1]).lower()
        if (a, b) in pairs:
            frm, to, reversed_ = a, b, False
        elif (b, a) in pairs:
            frm, to, reversed_ = b, a, True
        else:
            continue
        why = []
        cross = (pr.get("crossFilteringBehavior") or (None, "oneDirection"))[1]
        to_card = (pr.get("toCardinality") or (None, "one"))[1].lower()
        from_card = (pr.get("fromCardinality") or (None, "many"))[1].lower()
        if reversed_:
            edits[pr["fromColumn"][0]] = f"\tfromColumn: {pr['toColumn'][1]}"
            edits[pr["toColumn"][0]] = f"\ttoColumn: {pr['fromColumn'][1]}"
            why.append(f"{to} was listed first; the many side ({frm}) comes first, so the filter goes from {to} to {frm}")
            if "fromCardinality" in pr and "toCardinality" in pr:
                edits[pr["fromCardinality"][0]], edits[pr["toCardinality"][0]] = (f"\tfromCardinality: {to_card}",
                                                                                  f"\ttoCardinality: {from_card}")
                to_card, from_card = from_card, to_card
        holds = unique.get(to)
        set_props: dict[str, str] = {}
        if holds is False and to_card == "one":
            set_props["toCardinality"] = "many"
            set_props["crossFilteringBehavior"] = "oneDirection"
            why.append(f"{to}'s key is not unique in the rows now, so it is not a \"one\" side: many-to-many, filtering one way "
                       f"from {to} to {frm}, which does not repeat {frm}'s amounts")
        elif holds is True and to_card == "many":
            set_props["toCardinality"] = "one"
            why.append(f"{to}'s key holds in the rows now, so {to} is the \"one\" side")
        if str(cross) == "bothDirections" and "crossFilteringBehavior" not in set_props:
            set_props["crossFilteringBehavior"] = "oneDirection"
            others = _others_on(rels, to, frm)                          # MEET1: what else the filter reached
            why.append(f"it filtered both ways, so a filter on {frm} reached {to}"
                       + (f" and, through it, {' and '.join(others)}, which also point{'s' if len(others) == 1 else ''} at {to}" if others else " and back")
                       + f"; one way from {to} to {frm}")
        for prop, value in set_props.items():
            if prop in pr:
                edits[pr[prop][0]] = f"\t{prop}: {value}"
            else:
                inserts.setdefault(max(pr["fromColumn"][0], pr["toColumn"][0]), []).append(f"\t{prop}: {value}")
        if why:
            changed.append({"relationship": r["name"], "from": frm, "to": to, "why": "; ".join(why) + ".",
                            "key_counted": holds})
    out = []
    for i, x in enumerate(lines):
        out.append(edits.get(i, x))
        out.extend(inserts.get(i, []))
    return "\n".join(out), changed


def _tmdl_diff(path: str, old: str, new: str) -> dict:
    a, b = old.split("\n"), new.split("\n")
    d = list(difflib.unified_diff(a, b, f"{path} (in Fabric now)", f"{path} (with this fix)", n=2, lineterm=""))
    added = sum(1 for x in d if x.startswith("+") and not x.startswith("+++"))
    removed = sum(1 for x in d if x.startswith("-") and not x.startswith("---"))
    return {"name": path, "state": "changes" if d else "same", "added": added, "removed": removed, "diff": "\n".join(d[:160]),
            "words": f"{path}: {added} line{'' if added == 1 else 's'} added, {removed} removed, against the definition in Fabric now."}


# ------------------------------------------------------------------ the dry run ---------------------------------

def _fix(sid: str, pid, fid, option: str | None = None):
    p = _care().product(sid, pid)
    if p is None:
        return None, None, {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    fx = (p.get("fixes") or {}).get(fid) if isinstance(fid, str) else None
    if fx is None:
        return p, None, {"error": "That fix is not among the ones the report just read proposes.", "kind": "stale",
                         "hint": "Read the report again: the fixes come from its health check."}
    if option is not None and option not in [o["option"] for o in fx["card"]["options"]]:
        return p, fx, {"error": "That option is not offered for this fix.", "kind": "bad_request"}
    return p, fx, None


def _scope(kind: str) -> dict:
    from . import workload_api as W
    got = W.permissions(kind, W.token_scopes())
    return {"needs": got["needs"], "missing": got.get("missing")}


def _plan_change(tokens, p: dict, fx: dict, option: str, args: dict) -> dict:
    """What a writing fix would write: {item, route, part, before, after, diff, lines, counts} or {nothing: why}."""
    card, issue = fx["card"], fx["issue"]
    if option == "dedup_step":
        t, key = card["table"], card["key"]
        winner = args.get("winner")
        cols = {c.lower(): c for c in next(o for o in card["options"] if o["option"] == option)["columns"]}
        if winner is not None:
            if str(winner).lower() not in cols:
                return {"error": f"{t} has no column {str(winner)[:60]!r}; pick one of its columns or none.", "kind": "bad_request"}
            winner = cols[str(winner).lower()]
        k = _counts_now(tokens, p, t, key)
        lines = _count_lines(t, key, k)
        if not k["to_quarantine"]:
            return {"nothing": f"The source has no duplicate or missing key in {t} now, so the step would change nothing: the "
                               "counts decide. Read the report again after the next run.", "lines": lines, "counts": k}
        nb, why = _silver_notebook(tokens, p, t)
        if nb is None:
            return {"nothing": why, "lines": lines}
        after, why = dedup_after(nb["content"], t, key, str((plan_key_rule(p, t)) or (issue.get("evidence") or {}).get("rule") or "key"), winner)
        if after is None:
            return {"nothing": why, "lines": lines}
        lines.append(f"With this step, {_plural(k['to_quarantine'], 'row')} of {t} would go to the quarantine table on the next run "
                     "(counted now), and silver keeps one row per key.")
        return {"item": nb, "route": "notebooks", "kind": "silver_notebook", "before": nb["content"], "after": after,
                "diff": _nb_diff(nb["name"], nb["content"], after), "lines": lines, "args": {"winner": winner},
                "counts": {x: k[x] for x in ("rows", "nulls", "distinct", "repeats", "to_quarantine")}}
    if option == "quarantine":
        plan = _plan(p)
        r = card["relationship"] or {}
        rel = next((x for x in plan.relationships if x.source == r.get("source") and list(x.source_cols) == r.get("columns")
                    and x.target == r.get("target")), None)
        if rel is None:
            return {"nothing": "That reference is not in the plan any more."}
        nb, why = _silver_notebook(tokens, p, rel.source)
        if nb is None:
            return {"nothing": why}
        from .silver import _blank_rule
        after, why = quarantine_after(nb["content"], rel, _blank_rule(rel))
        if after is None:
            return {"nothing": why, "lines": card["lines"]}
        return {"item": nb, "route": "notebooks", "kind": "silver_notebook", "before": nb["content"], "after": after,
                "diff": _nb_diff(nb["name"], nb["content"], after), "lines": list(card["lines"]), "args": {}}
    # model_relationship
    m, why = _model(tokens, p)
    if m is None:
        return {"nothing": why}
    path = next((k for k, v in sorted(m["parts"].items()) if k.endswith(".tmdl") and re.search(r"(?m)^relationship\s", v or "")), None)
    if path is None:
        return {"nothing": f"{m['name']} has no relationships in its definition."}
    targets = sorted({j["to"] for j in card.get("joins") or []})
    plan = _plan(p)
    unique: dict = {}
    for t in targets:
        key = list((plan.keys.get(t) or ([], None))[0])
        if key:
            try:
                unique[t.lower()] = _counts_now(tokens, p, t, key)["holds"]
            except Exception:                                   # noqa: BLE001 — not counted: no cardinality change by it
                unique[t.lower()] = None
    after, changed = model_changes(m["parts"][path], card.get("joins") or [], unique)
    lines = [f"{c['from']} → {c['to']} (relationship {c['relationship']}): {c['why']}" for c in changed]
    if not changed:
        return {"nothing": f"{m['name']} relates these tables many-to-one and one way already, so it does not repeat amounts "
                           f"over them: the doubling is in the gold view {card['view']}, not in the model. Nothing to write in "
                           "the model.", "lines": list(card["lines"])}
    return {"item": {"name": m["name"], "item_id": m["item_id"], "workspace": m["workspace"], "content": m["parts"][path]},
            "route": "semanticModels", "kind": "semantic_model", "part": path, "parts": m["parts"], "before": m["parts"][path],
            "after": after, "diff": _tmdl_diff(path, m["parts"][path], after), "lines": lines, "args": {},
            "relationships": changed}


def plan_key_rule(p: dict, table: str) -> str | None:
    plan = _plan(p)
    got = plan.keys.get(table)
    return got[1] if got else None


def _token(pid: str, fid: str, option: str, args: dict, ch: dict) -> str:
    it = ch["item"]
    return "fix-" + _h(pid, fid, option, json.dumps(args, sort_keys=True), it["item_id"], ch.get("part") or "",
                       _h(ch["before"]), _h(ch["after"]))[:32]


def _clean_args(option: str, data: dict) -> dict:
    if option != "dedup_step":
        return {}
    w = data.get("winner")
    return {"winner": str(w)[:128] if isinstance(w, str) and w.strip() and _COL.match(w.strip()) else None}


def preview(tokens, sid: str, pid, fid, option, data: dict | None = None) -> dict:
    """A writing fix's dry run: the definition's diff against Fabric now, the counts that decide it, and a token for the
    confirm (none without the permission to write, or when there is nothing to write). Writes nothing."""
    option = str(option or "")
    if option not in WRITING:
        return {"error": "That option does not write; it has no dry run.", "kind": "bad_request"}
    p, fx, err = _fix(sid, pid, fid, option)
    if err:
        return err
    args = _clean_args(option, data or {})
    ch = _plan_change(tokens, p, fx, option, args)
    if ch.get("error"):
        return ch
    out = {"stage": "fix_preview", "who": "builder", "fix": fid, "class": fx["card"]["class"], "option": option,
           "label": LABEL[option], "title": _care().CHECKED_BY, "lines": ch.get("lines") or [], "note": NOTHING}
    if ch.get("nothing"):
        out.update(say=ch["nothing"], writes=False)
        _care().log("fix_preview", option=option, writes=False)
        return out
    from . import server
    with server.workload_tokens(tokens):
        scope = _scope(ch["kind"])
    it = ch["item"]
    out.update(item=it["name"], writes=True, change=ch["diff"], after_sha=_h(ch["after"])[:16],
               say=(f"Writes the definition of {it['name']} once, as you, with exactly this change"
                    + (f" to {ch['part']}" if ch.get("part") else "") + "; nothing else in it changes, no item is created or "
                    "deleted, and no row is deleted. " + RECORD),
               needs=scope["needs"])
    if ch["route"] == "semanticModels":
        out["relationships"] = ch["relationships"]
        out["after_words"] = "Refresh the model once afterwards (the report proposes it) so its tables follow the new relationships."
    elif option in KEEP_IT:
        out["after_words"] = KEEP_IT[option] + " The change shows in the next run of the pipeline."
    if scope.get("missing"):
        out["scope"] = (f"Your sign-in cannot write {it['name']} from Krusgraph: it does not carry {_and(scope['missing'])}, "
                        "and Krusgraph asks for no new permission for this. The dry run above is what it would write; make "
                        "the same change in Fabric, or ask an administrator for the permission.")
        _care().log("fix_preview", option=option, writes=True, permission=False)
        return out
    token = _token(p["id"], fid, option, args, ch)
    st = _care()._state(sid)
    st["fix_previews"] = {k: v for k, v in (st.get("fix_previews") or {}).items() if time.time() - v["at"] <= FIX_TTL}
    st["fix_previews"][token] = {"at": time.time(), "pid": p["id"], "fid": fid, "option": option, "args": args, "name": it["name"]}
    out["token"] = token
    _care().log("fix_preview", option=option, writes=True)
    return out


# ------------------------------------------------------------------ the confirm, the write, the record ------------

def _write(ch: dict, text: str) -> dict:
    """Update Item Definition of one item with `text` in its one changed part, as the person (inside workload_tokens)."""
    import base64
    from . import server
    from .deploy import write_and_wait
    from .notebook import envelope
    it = ch["item"]
    headers = server._headers(None)
    if ch["route"] == "notebooks":
        definition = envelope(it["name"], text)["definition"]
        typ = "Notebook"
    else:
        parts = dict(ch["parts"])
        parts[ch["part"]] = text
        definition = {"format": "TMDL", "parts": [{"path": k, "payload": base64.b64encode(v.encode("utf-8")).decode(),
                                                    "payloadType": "InlineBase64"} for k, v in sorted(parts.items())]}
        typ = "SemanticModel"
    return write_and_wait(f"{server.FABRIC}/v1/workspaces/{it['workspace']}/{ch['route']}/{it['item_id']}/updateDefinition",
                          {"definition": definition}, headers, mode="updated", item_id=it["item_id"], item_type=typ,
                          max_wait_seconds=60)


def confirm(tokens, sid: str, token, names, reason, actor: dict | None, gate=None) -> dict:
    """The confirm dialog's yes: the dry run's token, fresh and unused, and exactly its item's name; the dry run is made
    again and must give the same token. Then exactly the announced definition is written, once, and recorded."""
    from . import lifecycle as L, server
    C = _care()
    st = C._state(sid)
    pv = (st.get("fix_previews") or {}).pop(token, None) if isinstance(token, str) else None
    if not pv or time.time() - pv["at"] > FIX_TTL:
        return {"error": C.STALE, "kind": "stale", "hint": "Make the dry run again: a confirmation works once, for 15 minutes."}
    if not isinstance(names, list) or [str(n) for n in names] != [pv["name"]]:
        return {"error": "The name you confirmed is not the one the dry run showed; nothing was written.", "kind": "bad_request",
                "hint": "Confirm the name the dry run shows."}
    p, fx, err = _fix(sid, pv["pid"], pv["fid"], pv["option"])
    if err:
        return {**err, "kind": "stale"}
    ch = _plan_change(tokens, p, fx, pv["option"], pv["args"])
    if ch.get("error") or ch.get("nothing") or _token(p["id"], pv["fid"], pv["option"], pv["args"], ch) != token:
        C.log("fix_refused", reason="stale")
        return {"error": C.STALE, "kind": "stale", "hint": ch.get("nothing") or "The item changed in Fabric. Make the dry run again."}
    C._pass(gate, lambda: st.setdefault("fix_previews", {}).__setitem__(token, pv))      # SEC3: billing after the checks
    with server.workload_tokens(tokens):
        r = _write(ch, ch["after"])
    it = ch["item"]
    if r.get("status") != "Succeeded":
        C.log("fix_written", option=pv["option"], outcome="failed")
        return {"error": f"Fabric did not accept the new definition of {it['name']}; nothing was changed.", "kind": "failed",
                "hint": str((r.get("body") or {}).get("message") if isinstance(r.get("body"), dict) else r.get("note") or "")[:300]}
    card = fx["card"]
    item = {"name": it["name"], "item_id": it["item_id"], "workspace": it["workspace"], "route": ch["route"],
            **({"part": ch["part"]} if ch.get("part") else {})}
    ev = L.entry("fix", actor, [], L.clean_reason(reason), fix={"class": card["class"], "object": card["object"],
                 "option": pv["option"], "label": LABEL[pv["option"]]}, notebooks=[it["name"]], result="written")
    vb = L.version("before", ev["id"], {it["name"]: {**item, "content": ch["before"]}})
    va = L.version("after", ev["id"], {it["name"]: {**item, "content": ch["after"]}})
    ev["versions"] = {"before": vb["id"], "after": va["id"]}
    book = L.open_book(tokens, sid, p)
    book.write(ev, [vb, va])
    C.log("fix_written", option=pv["option"], outcome="ok", stored=book.where.get("stored"))
    done = (f"Wrote the new definition of {it['name']}: {ch['diff'].get('words', '')} Recorded in {book.where.get('line')}.")
    return {"stage": "fix_done", "who": "builder", "fix": pv["fid"], "option": pv["option"], "item": it["name"],
            "written": [it["name"]], "change": ev["id"], "done": done, "where": book.where,
            "after_words": KEEP_IT.get(pv["option"]) or ("Refresh the model once so its tables follow the new relationships."
                                                         if ch["route"] == "semanticModels" else ""),
            "undo": {"change": ev["id"], "label": "Undo this fix"}}


# ------------------------------------------------------------------ Undo: its own dry run and confirm -------------

def _undo_plan(tokens, sid: str, p: dict, change) -> dict:
    from . import lifecycle as L, server
    book = L.open_book(tokens, sid, p)
    events = book.events()
    ev = next((e for e in events if e.get("kind") == "fix" and e.get("id") == change), None)
    if ev is None or any(e.get("kind") == "fix_undo" and e.get("change") == change for e in events):
        return {"error": "That fix is not in the record, or it was undone already.", "kind": "stale"}
    vb = book.version((ev.get("versions") or {}).get("before")) or {}
    va = book.version((ev.get("versions") or {}).get("after")) or {}
    first = sorted((vb.get("notebooks") or {}).items())[:1]
    name, before = first[0] if first else (None, None)
    if not name or not before:
        return {"error": "The record has no version before this fix.", "kind": "not_found"}
    after = ((va.get("notebooks") or {}).get(name) or {}).get("content")
    ws, iid, route = before.get("workspace"), before.get("item_id"), before.get("route")
    with server.workload_tokens(tokens):
        headers = server._headers(None)
        listed = next((i for i in server._workspace_items(ws, headers) if str(i.get("id") or "").lower() == str(iid).lower()), None)
        if listed is None:
            return {"error": f"{name} is not in Fabric any more; Undo does not create it.", "kind": "not_found"}
        if route == "notebooks":
            parts = server._item_definition_parts(ws, "notebooks", iid, headers)
            now = parts.get("notebook-content.py") or ""
        else:
            parts = server._item_definition_parts(ws, "semanticModels", iid, headers, "TMDL")
            now = parts.get(before.get("part")) or ""
    ch = {"item": {"name": name, "item_id": iid, "workspace": ws}, "route": route, "part": before.get("part"), "parts": parts,
          "before": now, "after": before["content"]}
    if route == "notebooks":
        d = _nb_diff(name, now, before["content"], "in Fabric now", "the version before the fix")
    else:
        d = _tmdl_diff(before.get("part") or "", now, before["content"])
    if after is not None and now != after and now != before["content"]:
        d["changed_since"] = f"{name} was changed in Fabric since the fix; Undo overwrites that too."
    token = "fixundo-" + _h(p["id"], change, _h(now))[:32]
    return {"event": ev, "change": ch, "diff": d, "same": now == before["content"], "token": token, "book": book, "name": name}


def undo_preview(tokens, sid: str, pid, change) -> dict:
    """Undo's dry run: the version before the fix against the item in Fabric now, and a token. Writes nothing."""
    p = _care().product(sid, pid)
    if p is None:
        return {"error": "That data product is not one found for this sign-in. Open /app again.", "kind": "not_found"}
    plan = _undo_plan(tokens, sid, p, str(change or "")[:40])
    if plan.get("error"):
        return plan
    out = {"stage": "fix_undo_preview", "who": "builder", "change": plan["event"]["id"], "item": plan["name"],
           "fix": plan["event"].get("fix"), "diff": plan["diff"], "note": "This is the dry run of Undo: nothing is written until "
           "you confirm.", "where": plan["book"].where}
    if plan["same"]:
        out["say"] = f"{plan['name']} is already as before the fix; Undo has nothing to write."
        return out
    st = _care()._state(sid)
    st["fix_undos"] = {k: v for k, v in (st.get("fix_undos") or {}).items() if time.time() - v["at"] <= FIX_TTL}
    st["fix_undos"][plan["token"]] = {"at": time.time(), "pid": p["id"], "change": plan["event"]["id"], "name": plan["name"]}
    out.update(token=plan["token"], say=f"Undo writes the version from before the fix back to {plan['name']}, as you: only "
               "its definition; no item is deleted or created, and no row is deleted.")
    _care().log("fix_undo_preview")
    return out


def undo_confirm(tokens, sid: str, token, names, reason, actor: dict | None, gate=None) -> dict:
    """The Undo dialog's yes: the token, fresh and unused, and the item's name; the dry run again must give the same
    token. Then the version before is written back and the undo recorded. Never a delete."""
    from . import lifecycle as L, server
    C = _care()
    st = C._state(sid)
    pv = (st.get("fix_undos") or {}).pop(token, None) if isinstance(token, str) else None
    if not pv or time.time() - pv["at"] > FIX_TTL:
        return {"error": C.STALE, "kind": "stale", "hint": "Make Undo's dry run again: a confirmation works once, for 15 minutes."}
    if not isinstance(names, list) or [str(n) for n in names] != [pv["name"]]:
        return {"error": "The name you confirmed is not the one Undo's dry run showed; nothing was written.", "kind": "bad_request"}
    p = C.product(sid, pv["pid"])
    if p is None:
        return {"error": C.STALE, "kind": "stale", "hint": "Open /app again."}
    plan = _undo_plan(tokens, sid, p, pv["change"])
    if plan.get("error") or plan["token"] != token or plan["same"]:
        C.log("fix_undo_refused", reason="stale")
        return {"error": C.STALE, "kind": "stale", "hint": plan.get("error") or "The item changed in Fabric. Make Undo's dry run again."}
    C._pass(gate, lambda: st.setdefault("fix_undos", {}).__setitem__(token, pv))
    with server.workload_tokens(tokens):
        r = _write(plan["change"], plan["change"]["after"])
    ok = r.get("status") == "Succeeded"
    ev = L.entry("fix_undo", actor, [], L.clean_reason(reason), change=pv["change"], notebooks=[pv["name"]] if ok else [],
                 fix=plan["event"].get("fix"), **({} if ok else {"failed": [pv["name"]]}))
    plan["book"].write(ev)
    C.log("fix_undo", outcome="ok" if ok else "failed", stored=plan["book"].where.get("stored"))
    if not ok:
        return {"error": f"Fabric did not accept the version before for {pv['name']}; nothing was changed.", "kind": "failed"}
    return {"stage": "fix_undone", "who": "builder", "item": pv["name"], "written": [pv["name"]], "change": pv["change"],
            "done": f"Undo wrote the version from before the fix back to {pv['name']}. Recorded in {plan['book'].where.get('line')}."}


# ------------------------------------------------------------------ the one entry point of /app and the item ------

ACTIONS = ("fix_preview", "fix_confirm", "fix_recount", "fix_undo_preview", "fix_undo_confirm")
WRITES = ("fix_confirm", "fix_undo_confirm")


def handle(act: str, tokens, sid: str, data: dict, actor: dict | None, gate=None) -> dict:
    """One FIX1 action, for /app/api/care and the item's Lifecycle tab alike."""
    names = data.get("names")
    names = names if isinstance(names, list) and len(names) <= 5 else []
    if act == "fix_preview":
        return preview(tokens, sid, data.get("product"), data.get("fix"), data.get("option"), data)
    if act == "fix_recount":
        cols = data.get("columns")
        return recount(tokens, sid, data.get("product"), data.get("fix"), cols if isinstance(cols, list) else [])
    if act == "fix_confirm":
        return confirm(tokens, sid, str(data.get("token") or "")[:80], names, str(data.get("reason") or "")[:600], actor, gate)
    if act == "fix_undo_preview":
        return undo_preview(tokens, sid, data.get("product"), data.get("change"))
    if act == "fix_undo_confirm":
        return undo_confirm(tokens, sid, str(data.get("token") or "")[:80], names, str(data.get("reason") or "")[:600], actor, gate)
    return {"error": "That action is not offered here.", "kind": "bad_request"}
