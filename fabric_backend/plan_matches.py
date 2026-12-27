"""E2E1 (27 December 2026): the same customer, product and supplier across systems, in plan_backend's and validate_plan's
answers, behind the operator switch KRUSGRAPH_PLAN_MATCHES (off by default: every answer stays as before).

The candidates were only in the Krusgraph item's Check step (workload_api.count_matches), while the ingest plan said that
plan_backend names them and validate_plan counts them. With the switch on they do: the same rules (cross_match.py, and
concept_masters.py with KRUSGRAPH_CONCEPT_MASTERS), the same counts, one short line per candidate. Nothing is decided
here: a match is accepted in the item's Decide step, and no match is a relationship of the plan."""
from __future__ import annotations

import os

SWITCH = "KRUSGRAPH_PLAN_MATCHES"
_ON = {"1", "true", "yes", "on"}
MAX_LINES = 24
# The ingest plan's words for what comes after landing: which step names and counts these candidates.
AFTER_LANDING = {
    True: "plan_backend over the landed schemas together names the same candidates on the real column names, and "
          "validate_plan counts each on the rows.",
    False: "The Check step of the Krusgraph item in Fabric, over the landed schemas together, names the same candidates on "
           "the real column names and counts each on the rows."}
NOTE = {False: "Named by column names only; validate_plan counts each on the rows.",
        True: "Counted on the rows; nothing is linked. A person accepts a match in the Krusgraph item's Decide step; "
              "`review` is never offered for Accept."}


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


def section(p, execute=None) -> dict | None:
    """The `same_across_systems` part of an answer on a plan over several schemas; None with the switch off, on one
    schema, without a candidate, or when it cannot be worked out (the answer it sits in stands without it)."""
    from . import concept_masters as CM, cross_match as X, multi_schema
    if not on() or not multi_schema.is_multi(p.schema.schema):
        return None
    try:
        if execute is None:
            s = X.dotted(p.schema)
            found = {c: X.candidates(s, X.sides(s, c), c) for c in ("customer", *(CM.CONCEPTS if CM.on() else ()))}
            lines = [{"concept": c, "offer": "not_counted",
                      "line": f"{x['from']['schema']}.{x['from']['table'].split('.')[-1]}.{x['from']['column']} and "
                              f"{x['to']['schema']}.{x['to']['table'].split('.')[-1]}.{x['to']['column']}: {x['rule_name']}"}
                     for c, xs in found.items() for x in xs]
            out = {"counted": False}
        else:
            from .dialects import of
            d = of(execute)
            res = {"customer": X.count(p.schema, execute, d)} if len(X.sides(p.schema)) >= 2 else {}
            if CM.on():
                res |= CM.count(p.schema, execute, d)
            lines = [{"id": x["id"], "concept": c, "offer": (x.get("counts") or {}).get("offer") or "not_counted",
                      "line": X.line(x), **({"warnings": w} if (w := (x.get("counts") or {}).get("warnings")) else {})}
                     for c, r in res.items() for x in r["candidates"]]
            order = {"accept": 0, "finding": 1, "review": 2}
            lines.sort(key=lambda x: order.get(x["offer"], 3))
            out = {"counted": True, "summary": {c: X.summary(r) for c, r in res.items() if r["candidates"]}}
    except Exception:                                                    # noqa: BLE001 - never breaks the plan or check
        return None
    if not lines:
        return None
    more = {"more": f"{len(lines) - MAX_LINES} more not shown."} if len(lines) > MAX_LINES else {}
    return {**out, "matches": lines[:MAX_LINES], **more, "note": NOTE[out["counted"]]}
