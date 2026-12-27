"""Round MIGKEYS1 (27 December 2026): declared, then counted. Each key and link the source's export declares gets a
`declared_status` from Fabric's count of the landed rows, behind KRUSGRAPH_MIGRATION_KEYS (off by default; off, every
plan and answer is as before).

Snowflake and Databricks declare PRIMARY KEY, UNIQUE and FOREIGN KEY constraints without enforcing them on ordinary
tables, so a declared key can be wrong from the first day. Here the source's declaration and Fabric's count stay two
separate statements:

    holds        a key: unique and without NULLs in every row; a link: every row with a value finds its parent
    duplicates   a key with duplicate rows, with the count
    nulls        a key with NULLs in its columns, with the count
    orphans      a link whose rows point at nothing, with the count and the share
    not_counted  not landed yet, the table or a column is missing in Fabric, or the count failed, with the reason

Only `holds` is offered as a key or link (`offered`); every other counted status is a finding. The keys and links
Krusgraph's own rules find (K2-K6, R1-R6) and the source did not declare are listed apart, under `undeclared`.

The counts are validate_plan's (evidence.validate), the same call plan_migration and migration_compare already make on
the Fabric side; nothing here runs a query. With the source's before-counts (the counting query of compare.py, run by
the user in the source) the source's own duplicates and orphans are shown next to Fabric's. Only counts leave a side.

With KRUSGRAPH_FK1 on, the NOT ENFORCED statements of key_constraints.draft are drafted for the declared keys and links
that hold, and each entry names its statement. Krusgraph runs none of them.
"""
from __future__ import annotations

import os

from . import metadata as md
from . import semantic

ENV = "KRUSGRAPH_MIGRATION_KEYS"
_ON = ("1", "true", "yes", "on")
STATUSES = ("holds", "duplicates", "nulls", "orphans", "not_counted")
NOT_LANDED = "not counted yet: no Fabric side was counted (land the tables, then count them with fabric_schema or migration_compare)"
HOSTED_NOT_LANDED = "not counted yet: migration_plan reads only the export; migration_compare counts each on the landed rows"


def on(environ=None) -> bool:
    """KRUSGRAPH_MIGRATION_KEYS: declared_status in plan_migration, migration_plan and migration_compare. Off by default."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def declared_in(source: str) -> str:
    return f"declared in {md.LABEL[source]}, not enforced"


def _low(cols) -> tuple:
    return tuple(str(c).lower() for c in cols)


def _key_status(k: dict) -> dict:
    n, nulls, distinct = int(k.get("rows") or 0), int(k.get("nulls") or 0), int(k.get("distinct") or 0)
    counted = {"rows": n, "nulls": nulls, "distinct": distinct}
    if n == 0:
        return {"declared_status": "not_counted", "reason": "the table is empty in Fabric: nothing to count", "fabric_counted": counted}
    if nulls:
        return {"declared_status": "nulls", "nulls": nulls, "fabric_counted": counted,
                "says": f"Fabric counted {nulls} of {n} rows with a NULL in the key"}
    if distinct < n:
        return {"declared_status": "duplicates", "duplicates": n - distinct, "fabric_counted": counted,
                "says": f"Fabric counted {n - distinct} duplicate rows ({distinct} distinct values in {n} rows)"}
    return {"declared_status": "holds", "fabric_counted": counted, "says": f"Fabric counted it unique in all {n} rows"}


def _rel_status(r: dict) -> dict:
    with_value, orphans = int(r.get("rows_with_value") or 0), int(r.get("orphans") or 0)
    counted = {"rows_with_value": with_value, "orphans": orphans}
    if with_value == 0:
        return {"declared_status": "not_counted", "reason": "no rows with a value in Fabric: nothing to count", "fabric_counted": counted}
    if orphans:
        share = round(orphans / with_value, 4)
        return {"declared_status": "orphans", "orphans": orphans, "share": share, "fabric_counted": counted,
                "says": f"Fabric counted {orphans} of {with_value} rows ({round(100 * share, 1)}%) pointing at nothing"}
    out = {"declared_status": "holds", "fabric_counted": counted,
           "says": f"Fabric counted a parent for all {with_value} rows with a value"}
    if "; but" in str(r.get("verdict", "")):
        out["note"] = str(r["verdict"]).split("; but", 1)[1].strip()
    return out


def _not_counted(reason: str) -> dict:
    return {"declared_status": "not_counted", "reason": reason}


def _reason_of(not_counted: dict, ident: str) -> str:
    ev = not_counted.get(ident)
    if ev:
        return ev if str(ev).startswith("not counted") else f"not counted: {ev}"
    return "not counted: validate_plan did not reach it (max_items or the call's time)"


def _source_keys(sp: dict | None, before: dict | None, table: str, cols) -> dict | None:
    """The source's own count of a declared key, from the before-counts (rows, key_distinct, key_null)."""
    t = str(table).lower()
    if not before or not sp or (sp["tables"].get(t) or {}).get("key") != list(_low(cols)):
        return None
    try:
        rows, distinct, nulls = (int(before[f"{m}|{t}"]) for m in ("rows", "key_distinct", "key_null"))
    except (KeyError, TypeError, ValueError):
        return None
    return {"rows": rows, "duplicates": rows - nulls - distinct, "nulls": nulls}


def _source_link(sp: dict | None, before: dict | None, source: str, cols, target: str) -> dict | None:
    from .compare import link_id
    if not before or not sp:
        return None
    lid = link_id({"source": str(source).lower(), "cols": list(_low(cols)), "target": str(target).lower()})
    try:
        return {"orphans": int(before[f"orphans|{lid}"])}
    except (KeyError, TypeError, ValueError):
        return None


def status(m, p, model: dict, validation: dict | None, *, sp: dict | None = None, before: dict | None = None,
           landed: bool = False, not_landed: str = NOT_LANDED, item_kind: str = "", fk_on: bool | None = None) -> dict:
    """declared_status for the plan's report.

    m           the source's metadata (metadata.SourceModel); what it declares is listed, whether or not it is in the plan
    p           the plan (keys and relationships in the Fabric side's spelling when the plan was made on the landed schema)
    model       report["model"] of plan.build: the declared keys and links as matched, and what was not applied
    validation  evidence.validate's answer on the Fabric side, or None when nothing was counted there
    sp, before  compare.spec on the source's names and the before-counts, for the source's own count (optional)
    landed      True when the plan was made on the landed Fabric schema (a table missing there was not landed)
    """
    from .. import key_constraints as kc
    from ..evidence import item_id
    from ..infer import RULES
    src = md.LABEL[m.source]
    plan_rule = md.rule(m.source)
    said = declared_in(m.source)
    counted_keys = {k["table"]: k for k in (validation or {}).get("keys") or []}
    counted_rels = {(r["source"], _low(r.get("columns") or []), r["target"]): r for r in (validation or {}).get("relationships") or []
                    if not r.get("kind")}
    not_counted = {x["id"]: x.get("evidence") for x in (validation or {}).get("not_counted") or []}
    reasons = {x["object"]: x["why"] for x in model.get("not_applied") or []}
    matched = model.get("matched") or {}
    plan_keys = model.get("keys") or {}
    plan_links = {(x["source"], _low(x["source_cols"]), x["target"]): x for x in model.get("links") or []}

    def missing(table: str) -> str:
        return (f"not counted: {table} is not in the Fabric schema (not landed, or named differently)" if landed
                else f"not counted: {table} is not on the side the plan is made for")

    keys, links = [], []
    for t in sorted((t for t in m.tables.values() if t.kind != "view"), key=lambda t: t.name.lower()):
        declared = ([(t.primary_key, "PRIMARY KEY")] if t.primary_key else []) + [(u, "UNIQUE") for u in t.uniques]
        for n, (cols, how) in enumerate(declared):
            e = {"table": t.name, "columns": list(cols), "declared": how, "declared_in": said, "rule": "K0",
                 "rule_means": RULES["K0"], "plan_rule": plan_rule}
            fab = matched.get(t.name)
            if n > 0:
                e.update(_not_counted("not counted: the plan takes one key per table (the primary key or the first UNIQUE)"))
            elif fab is None:
                e.update(_not_counted(missing(t.name)))
            elif fab not in plan_keys or _low(plan_keys[fab]["columns"]) != _low(cols):
                why = reasons.get(f"{t.name} {how} ({', '.join(cols)})")
                e.update(_not_counted(f"not counted: {why}" if why else "not counted: the plan uses another key for this table"))
            elif validation is None:
                e.update(_not_counted(not_landed))
            elif fab in counted_keys:
                e.update(_key_status(counted_keys[fab]))
            else:
                e.update(_not_counted(_reason_of(not_counted, f"key:{fab}")))
            if n == 0 and fab is not None:
                e["fabric_table"] = fab
            s = _source_keys(sp, before, t.name, cols) if n == 0 else None
            if s is not None:
                e["source_counted"] = s
            keys.append(e)
        for fk in t.foreign_keys:
            label = f"{t.name}.{fk['name'] or '+'.join(fk['columns'])} -> {fk['ref_table']}"
            e = {"source": t.name, "source_cols": list(fk["columns"]), "target": fk["ref_table"], "target_cols": list(fk["ref_columns"]),
                 "constraint": fk.get("name"), "declared": "FOREIGN KEY", "declared_in": said, "rule": "R0",
                 "rule_means": RULES["R0"], "plan_rule": plan_rule}
            fs, ft = matched.get(t.name), matched.get(fk["ref_table"]) or next(
                (v for k, v in matched.items() if k.lower() == str(fk["ref_table"]).lower()), None)
            x = next((v for (s_, c_, t_), v in plan_links.items()
                      if s_ == fs and t_ == ft and v.get("constraint") == fk.get("name")
                      and len(c_) == len(fk["columns"])), None) if fs and ft else None
            if x is None:
                if label in reasons:
                    why = reasons[label]
                    gone = "table" in why and "not on the side" in why
                    e.update(_not_counted(missing(fk["ref_table"] if fs else t.name) if gone else f"not counted: {why}"))
                elif fs is None or ft is None:
                    e.update(_not_counted(missing(t.name if fs is None else fk["ref_table"])))
                else:
                    e.update(_not_counted("not counted: the link is not in the plan (its target key was not used)"))
            else:
                ident = (x["source"], _low(x["source_cols"]), x["target"])
                e["fabric"] = {"source": x["source"], "source_cols": x["source_cols"], "target": x["target"], "target_cols": x["target_cols"]}
                if validation is None:
                    e.update(_not_counted(not_landed))
                elif ident in counted_rels:
                    e.update(_rel_status(counted_rels[ident]))
                else:
                    e.update(_not_counted(_reason_of(not_counted, f"rel:{x['source']}.{'+'.join(x['source_cols'])}>{x['target']}")))
            s = _source_link(sp, before, t.name, fk["columns"], fk["ref_table"])
            if s is not None:
                e["source_counted"] = s
            links.append(e)

    undeclared = []
    for table, (cols, rule) in p.keys.items():
        if rule == plan_rule or rule == "K1" or semantic.is_rule(rule):    # MIGSEM1: the semantic layer's are its own
            continue
        u = {"table": table, "columns": list(cols), "rule": rule,
             "declared_in": f"not declared in {src}: a candidate by Krusgraph's rule {rule}"}
        if validation is not None:
            u.update(_key_status(counted_keys[table]) if table in counted_keys else _not_counted(_reason_of(not_counted, f"key:{table}")))
        undeclared.append({**_rename(u), "kind": "key"})
    for i, r in enumerate(p.relationships):
        if r.rule in (plan_rule, "confirmed") or semantic.is_rule(r.rule):
            continue
        u = {"source": r.source, "source_cols": list(r.source_cols), "target": r.target, "target_cols": list(r.target_cols),
             "rule": r.rule,
             "declared_in": f"not declared in {src}: a candidate by Krusgraph's rule {r.rule}"}
        if validation is not None:
            hit = counted_rels.get((r.source, _low(r.source_cols), r.target))
            u.update(_rel_status(hit) if hit else _not_counted(_reason_of(not_counted, item_id(p, ("rel", i)))))
        undeclared.append({**_rename(u), "kind": "link"})

    ddl = _ddl(p, keys, links, counted_keys, counted_rels, validation, item_kind, kc.on() if fk_on is None else fk_on)
    tally = {s: sum(1 for e in keys + links if e["declared_status"] == s) for s in STATUSES}
    findings = [_finding(e) for e in keys + links if e["declared_status"] in ("duplicates", "nulls", "orphans")]
    out = {
        "says": (f"{src} declared {len(keys)} keys and {len(links)} links, and enforces none of them. "
                 + ("Fabric counted: " + ", ".join(f"{v} {k}" for k, v in tally.items() if v) + ". " if validation is not None
                    else "Fabric has not counted them yet. ")
                 + "Only a declared key or link that holds in Fabric's count is offered; the others are findings. "
                 + f"{len(undeclared)} candidates of Krusgraph's own rules are not declared in {src} and are listed apart."),
        "counts": tally,
        "keys": keys, "links": links,
        "offered": {"keys": [e["fabric_table"] for e in keys if e["declared_status"] == "holds"],
                    "links": [f"{e['fabric']['source']}({', '.join(e['fabric']['source_cols'])}) -> {e['fabric']['target']}"
                              for e in links if e["declared_status"] == "holds"]},
        "findings": findings,
        "undeclared": undeclared,
        "ddl": ddl,
    }
    return out


def _rename(u: dict) -> dict:
    """An undeclared candidate's count is `counted_status`, never `declared_status`."""
    if "declared_status" in u:
        u["counted_status"] = u.pop("declared_status")
    return u


def _finding(e: dict) -> str:
    what = (f"{e['table']} ({', '.join(e['columns'])}) {e['declared']}" if "table" in e
            else f"{e['source']}({', '.join(e['source_cols'])}) -> {e['target']} FOREIGN KEY")
    src = e.get("source_counted")
    extra = ""
    if src is not None and "duplicates" in src and e["declared_status"] == "duplicates":
        extra = f"; the source's own count: {src['duplicates']} duplicate rows"
    elif src is not None and "orphans" in src and e["declared_status"] == "orphans":
        extra = f"; the source's own count: {src['orphans']} orphans"
    return f"{what}: {e['declared_in']}; {e['says']}{extra}. Not offered as a {'key' if 'table' in e else 'link'}."


def _ddl(p, keys, links, counted_keys, counted_rels, validation, item_kind, fk_on) -> dict:
    """FK1's NOT ENFORCED draft for the declared keys and links that hold; each entry gets `ddl` (a name or None)."""
    from .. import key_constraints as kc
    for e in keys + links:
        e["ddl"] = None
    if not fk_on:
        return {"drafted": False, "why": f"{kc.SWITCH} is off: no statements are drafted"}
    if validation is None:
        return {"drafted": False, "why": "nothing was counted in Fabric, so no statement is drafted"}
    hold_keys = {e["fabric_table"] for e in keys if e["declared_status"] == "holds"}
    hold_links = {(e["fabric"]["source"], _low(e["fabric"]["source_cols"]), e["fabric"]["target"])
                  for e in links if e["declared_status"] == "holds"}
    only = {"keys": [k for t, k in counted_keys.items() if t in hold_keys],
            "relationships": [r for i, r in counted_rels.items() if i in hold_links]}

    from types import SimpleNamespace
    cut = SimpleNamespace(schema=p.schema, keys={t: v for t, v in p.keys.items() if t in hold_keys}, extended=[],
                          relationships=[r for r in p.relationships if (r.source, _low(r.source_cols), r.target) in hold_links])
    d = kc.draft(cut, only, item_kind, kc.now())     # the plan cut to what holds, so FK1 drafts nothing else
    by_key = {s["table"]: s["name"] for s in d["statements"] if s["kind"] == "primary_key"}
    by_rel = {(s["table"], _low(sorted(s["columns"])), s["references"]["table"]): s["name"] for s in d["statements"] if s["kind"] == "foreign_key"}
    left = {x["id"]: x["reason"] for x in d["left_out"]}
    for e in keys:
        if e["declared_status"] == "holds":
            e["ddl"] = by_key.get(e["fabric_table"])
            if e["ddl"] is None:
                e["ddl_left_out"] = left.get(f"key:{e['fabric_table']}", "not drafted")
    for e in links:
        if e["declared_status"] == "holds":
            f = e["fabric"]
            e["ddl"] = by_rel.get((f["source"], _low(sorted(f["source_cols"])), f["target"]))
            if e["ddl"] is None:
                e["ddl_left_out"] = left.get(f"rel:{f['source']}.{'+'.join(f['source_cols'])}>{f['target']}", "not drafted")
    return {"drafted": True, "runs": d["runs"], "note": d["note"], "counted_at": d["counted_at"], "summary": d["summary"],
            "statements": [{k: s[k] for k in ("kind", "name", "table", "columns", "sql")} for s in d["statements"]],
            "script": d["script"], "sources": d["sources"]}
