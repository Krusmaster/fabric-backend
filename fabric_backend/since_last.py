"""What has changed since last time (round CS1, 9 December 2026).

When a customer comes back to a source that already has a saved plan (the Krusgraph item in Fabric, or "Start
Krusgraph" in the AI assistant), this says what has changed since that plan was saved: new and removed tables and
columns, keys that no longer hold, and checks that now fail. It then offers one step, a dry run of the update; nothing
is built without that dry run and the user's yes.

Nothing new is compared here. The pieces are the engine's own:

  the saved plan       review_plan's file (the item's review.json, or a file the user keeps in their repository), or the
                       drift monitor's snapshot in krusgraph.plans (monitor.save: one row per run, plan_json)
  tables and columns   drift.snapshot_diff, the drift monitor's and review_plan's comparison of two snapshots
  keys                 the same diff's keys_changed (the rules now infer another key), and a key whose check against the
                       rows failed in this answer
  checks               review.build's check status per key and link (passed, failed, stale, not_checked), next to the
                       status the saved file recorded; the drift monitor's snapshot records no check, so there "before"
                       is not known and is said so

compare() is pure: it gets the saved plan and today's review file and returns names and counts, never a row value.
read_saved() is the one read: the latest snapshot for this source in krusgraph.plans, through the SQL analytics
endpoint as the signed-in user. When something cannot be compared (no saved plan, another source, no access) the
answer says so in words, with state "no_saved_plan" or "not_compared"; it never guesses.
"""
from __future__ import annotations

import json
import re

from .drift import snapshot_diff as _diff

LISTED = 20                       # names shown per list; the counts are always whole
OWN_TABLES = re.compile(r"^krusgraph_", re.I)     # krusgraph_plans, krusgraph_health on a lakehouse without schemas
ORIGIN = {"review_file": "your saved review file", "item": "the plan saved in this Krusgraph item",
          "plans_table": "the drift monitor's saved plan (krusgraph.plans)"}
NO_SAVED = ("No saved plan for this source, so there is nothing to compare with. A plan is saved by review_plan (its "
            "file, passed to start as plan.previous) or by the drift monitor (krusgraph.plans).")


# ------------------------------------------------------------------ the read --------------------------------------

def plans_sql(schemas_enabled: bool, source_key: str) -> tuple[str, str]:
    """(exists, latest): T-SQL for the SQL analytics endpoint. The plans table is the drift monitor's (monitor.PLANS,
    monitor.PLANS_FLAT); the source key is "<lakehouse id>/<schema>" as the monitor writes it, compared without case."""
    schema, table = ("krusgraph", "plans") if schemas_enabled else ("dbo", "krusgraph_plans")
    key = str(source_key).replace("'", "''").lower()
    exists = (f"SELECT COUNT(*) AS n FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = '{schema}' "
              f"AND TABLE_NAME = '{table}'")
    latest = (f"SELECT TOP 1 plan_json, taken_at FROM [{schema}].[{table}] WHERE LOWER(source) = '{key}' "
              f"ORDER BY taken_at DESC")
    return exists, latest


def read_saved(execute, schemas_enabled: bool, source_key: str) -> dict | None:
    """The drift monitor's latest snapshot of this source: {snapshot, saved_at}, or None when the table or a row for
    this source is not there. Raises when the endpoint cannot be read (the caller says so)."""
    exists, latest = plans_sql(schemas_enabled, source_key)
    found = execute(exists)
    if not found or int(next(iter(found[0].values()), 0) or 0) == 0:
        return None
    rows = execute(latest)
    if not rows:
        return None
    row = {str(k).lower(): v for k, v in rows[0].items()}
    snap = json.loads(row.get("plan_json") or "null")
    if not isinstance(snap, dict) or not isinstance(snap.get("tables"), dict):
        return None
    at = row.get("taken_at")
    return {"snapshot": snap, "saved_at": (at.isoformat() if hasattr(at, "isoformat") else str(at or ""))[:16] or None}


# ------------------------------------------------------------------ the comparison --------------------------------

def no_saved_plan(why: str = NO_SAVED) -> dict:
    return {"state": "no_saved_plan", "changed": False, "say": why, "lines": [], "not_compared": [why]}


def not_compared(why: str, origin: str | None = None) -> dict:
    said = f"Not compared: {why}"
    return {"state": "not_compared", "changed": False, "saved": {"from": ORIGIN.get(origin or "", origin)} if origin else None,
            "say": said if said.endswith(".") else said + ".", "lines": [], "not_compared": [why]}


def _own(snap: dict) -> dict:
    """The snapshot without Krusgraph's own tables (krusgraph_plans and krusgraph_health sit next to the source's
    tables on a lakehouse without schemas, and are not the customer's data)."""
    return {**snap, "tables": {t: v for t, v in (snap.get("tables") or {}).items() if not OWN_TABLES.match(t)},
            "relationships": [r for r in snap.get("relationships") or []
                              if not OWN_TABLES.match(r.get("source", "")) and not OWN_TABLES.match(r.get("target", ""))]}


def _what(it: dict) -> str:
    if it.get("type") == "key":
        return f"key of {it.get('table')}"
    return f"link {it.get('source')}.{'+'.join(it.get('columns') or [])} -> {it.get('target')}"


def _n(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else (many or one + 's')}"


def compare(previous: dict | None, review: dict, *, origin: str = "review_file", saved_at: str | None = None,
            counted: bool = False) -> dict:
    """What changed from the saved plan (`previous`: a review file, or {"snapshot": ...} from krusgraph.plans) to
    today's review file. `counted` says whether this review's checks were counted against the rows just now; when they
    were not, a check is reported as it stands in the file and the answer says that it was not counted again."""
    if not previous or not isinstance(previous.get("snapshot"), dict):
        return no_saved_plan()
    if not isinstance(review, dict) or not isinstance(review.get("snapshot"), dict):
        return not_compared("today's plan could not be read", origin)
    ps, rs = previous.get("source") or {}, review.get("source") or {}
    differs = [k for k in ("source", "schema") if ps.get(k) and rs.get(k) and str(ps[k]).lower() != str(rs[k]).lower()]
    if differs:
        return not_compared(f"the saved plan is for another {' and '.join(differs)} "
                            f"({', '.join(str(ps.get(k)) for k in differs)})", origin)
    d = _diff(_own(previous["snapshot"]), _own(review["snapshot"]))
    before = {it.get("id"): (it.get("check") or {}).get("status", "not_checked") for it in previous.get("items") or []
              if isinstance(it, dict)}
    has_checks = bool(previous.get("items"))
    items = [it for it in review.get("items") or [] if isinstance(it, dict)]
    failing = []
    for it in items:
        c = it.get("check") or {}
        if c.get("status") != "failed":
            continue
        was = before.get(it.get("id"))
        failing.append({"id": it.get("id"), "type": it.get("type"), "what": _what(it),
                        "before": was if has_checks and was is not None else ("new in the plan" if has_checks else "not recorded"),
                        "new": (not has_checks) or was != "failed"})
    stale = [it.get("id") for it in items if (it.get("check") or {}).get("status") == "stale"]
    keys_changed = [{"table": k["table"], "from": k["from"], "to": k["to"], "from_rule": k["from_rule"], "to_rule": k["to_rule"]}
                    for k in d["keys_changed"]]
    keys_failing = [f for f in failing if f["type"] == "key"]
    key_tables = {k["table"].lower() for k in keys_changed}
    keys_gone = keys_changed + [{"table": f["id"].split(":", 1)[1], "check": "failed", "before": f["before"]}
                                for f in keys_failing if f["id"].split(":", 1)[1].lower() not in key_tables]
    checks_now = [f for f in failing if f["new"]]
    counts = {"tables_added": len(d["tables_added"]), "tables_removed": len(d["tables_removed"]),
              "columns_added": len(d["columns_added"]), "columns_removed": len(d["columns_removed"]),
              "types_changed": len(d["types_changed"]), "keys_no_longer_hold": len(keys_gone),
              "links_added": len(d["relationships_added"]), "links_removed": len(d["relationships_removed"]),
              "checks_failing": len(failing), "checks_now_failing": len(checks_now), "checks_stale": len(stale)}
    not_done = []
    if not counted:
        not_done.append("The checks were not counted against the rows again here: each check is as the file last "
                        "recorded it" + (f", and {_n(len(stale), 'check')} rest on a table that changed (stale)." if stale else "."))
    if not has_checks:
        not_done.append("The saved plan records no check results, so whether a failing check also failed before is not known.")
    changed = any(counts[k] for k in ("tables_added", "tables_removed", "columns_added", "columns_removed", "types_changed",
                                      "keys_no_longer_hold", "links_added", "links_removed", "checks_now_failing"))
    parts = []
    for k, one in (("tables_removed", "table removed"), ("tables_added", "new table"), ("columns_removed", "column removed"),
                   ("columns_added", "new column"), ("types_changed", "column with a new type")):
        if counts[k]:
            parts.append(_n(counts[k], one, {"table removed": "tables removed", "column removed": "columns removed",
                                             "column with a new type": "columns with a new type"}.get(one)))
    if counts["keys_no_longer_hold"]:
        parts.append(_n(counts["keys_no_longer_hold"], "key no longer holds", "keys no longer hold"))
    if counts["checks_now_failing"]:
        parts.append(_n(counts["checks_now_failing"], "check now fails", "checks now fail"))
    since = f"Since {ORIGIN.get(origin, origin)}" + (f" ({saved_at})" if saved_at else "")
    say = (f"{since}: " + ", ".join(parts) + ".") if parts else (
        f"{since}: no table, column or key changed" + ("; no check that held now fails." if counted and has_checks else "."))
    lines = []
    if d["tables_removed"]:
        lines.append("Tables removed: " + ", ".join(d["tables_removed"][:LISTED]) + _more(d["tables_removed"]))
    if d["tables_added"]:
        lines.append("New tables: " + ", ".join(d["tables_added"][:LISTED]) + _more(d["tables_added"]))
    if d["columns_removed"]:
        cs = [f"{c['table']}.{c['column']}" for c in d["columns_removed"]]
        lines.append("Columns removed: " + ", ".join(cs[:LISTED]) + _more(cs))
    if d["columns_added"]:
        cs = [f"{c['table']}.{c['column']}" for c in d["columns_added"]]
        lines.append("New columns: " + ", ".join(cs[:LISTED]) + _more(cs))
    if d["types_changed"]:
        cs = [f"{c['table']}.{c['column']} ({c['from']} -> {c['to']})" for c in d["types_changed"]]
        lines.append("New types: " + ", ".join(cs[:LISTED]) + _more(cs))
    for k in keys_gone[:LISTED]:
        if "check" in k:
            lines.append(f"The key of {k['table']} failed its check against the rows" + (f" (before: {k['before']})." if k["before"] != "not recorded" else "."))
        else:
            lines.append(f"The key of {k['table']} no longer holds as saved: {'+'.join(k['from']) or 'none'} ({k['from_rule']}) "
                         f"is now {'+'.join(k['to']) or 'none'} ({k['to_rule']}).")
    if checks_now:
        ws = [f["what"] for f in checks_now if f["type"] != "key"]
        if ws:
            lines.append("Checks that now fail: " + ", ".join(ws[:LISTED]) + _more(ws))
    return {"state": "compared", "changed": changed,
            "saved": {"from": ORIGIN.get(origin, origin), "origin": origin, "plan_id": previous.get("plan_id"),
                      "saved_at": saved_at},
            "today": {"plan_id": review.get("plan_id")},
            "counts": counts, "say": say, "lines": lines,
            "tables_added": d["tables_added"][:LISTED], "tables_removed": d["tables_removed"][:LISTED],
            "columns_added": [f"{c['table']}.{c['column']}" for c in d["columns_added"]][:LISTED],
            "columns_removed": [f"{c['table']}.{c['column']}" for c in d["columns_removed"]][:LISTED],
            "types_changed": [f"{c['table']}.{c['column']}" for c in d["types_changed"]][:LISTED],
            "keys_no_longer_hold": keys_gone[:LISTED], "checks_now_failing": checks_now[:LISTED],
            "not_compared": not_done,
            "note": "Names and counts, never a row value."}


def saved_at(review: dict) -> str | None:
    """When a review file was last checked: its latest check's checked_at (a file records no other time)."""
    times = [str((it.get("check") or {}).get("checked_at") or "") for it in review.get("items") or [] if isinstance(it, dict)]
    times = [t for t in times if t]
    return max(times) if times else None


def _more(names: list) -> str:
    return f" and {len(names) - LISTED} more." if len(names) > LISTED else "."


def from_snapshot(saved: dict, source: dict) -> dict:
    """The drift monitor's snapshot in the shape compare() reads: no items, so no check is known from before."""
    from .review import plan_id
    snap = saved["snapshot"]
    try:
        pid = plan_id(snap)
    except (KeyError, TypeError):
        pid = None
    # the row was found by this source's key (lakehouse id and schema), so the source is the same by construction
    return {"snapshot": snap, "items": [], "plan_id": pid, "source": {"source": source.get("source")}}
