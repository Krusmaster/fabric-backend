"""Round APPGAP1 (27 December 2026): the studio view's map on the sample shop.

Before this round the map on the right of /app's split view stayed on "Not started" through the sample's Check, Decide
and dry run, while the chat said "7 tables, 6 links, 1 needs you": the sample's steps run outside the studio capture
(guided_app._sample_step, APSAMPLE1), so the studio state had nothing to build from. Now, only while
KRUSGRAPH_STUDIO_VIEW is on, each sample step keeps what the map needs in the session's studio memory:

- the decisions the person made on the sample's Decide; the state is made from the shop's review file as the sample's
  Check counted it (review_of: validate_plan on seed.py's rows, the same counts the chat's Check says, and the one
  proposed link that waits for a decision);
- after the sample's dry run, one card per item the start tool's answer names (found.dry_runs: the name and its line),
  marked as the sample's.

The state is then the ordinary studio state (studio_state version 2) with three changes: `sample` is true, the Built
stage says the sample builds nothing instead of offering Create, and the Lineage stage says there is no workspace to
read. Nothing here reads Fabric or writes anything; the state is kept in memory with the session and dropped as soon
as the person takes a step on their own data. With the switch off nothing is kept and every answer is as before.
"""
from __future__ import annotations

import threading
import time

KEY = "sample"                                  # the entry in guided_studio.STUDIO for this session
PLACE = {"workspace": "", "source": "Sample shop", "schema": "shop"}
PRODUCT = "Sample shop · shop"
# start_flow's sample names its items by tool (found.would_build); AP2's card kinds by the same tool
TOOL_KIND = {"create_pipeline": "pipeline", "create_semantic_model": "semantic_model", "create_report": "report",
             "create_data_agent": "data_agent", "create_backend": "graphql", "create_ontology": "ontology"}
TYPE = {"pipeline": "DataPipeline", "semantic_model": "SemanticModel", "report": "Report", "data_agent": "DataAgent",
        "graphql": "GraphQLApi", "ontology": "Ontology"}
BUILT_WHY = "This is the sample shop, not your Fabric: it builds nothing. Use my own Fabric to build."
LINEAGE_WHY = "The sample shop has no workspace, so there is no lineage to read."


def cards_of(out: dict) -> list[dict] | None:
    """The sample dry run's items as AP2-shaped cards (guided_build.card's keys that studio_state.app_card reads):
    one per name in found.dry_runs, its kind from found.would_build's tool. None when the answer is not a dry run."""
    found = out.get("found") if isinstance(out, dict) else None
    dry = (found or {}).get("dry_runs") if isinstance(found, dict) else None
    if not isinstance(dry, list) or not dry:
        return None
    tools = {str(w.get("name")): str(w.get("tool")) for w in found.get("would_build") or [] if isinstance(w, dict)}
    cards = []
    for d in dry:
        if not isinstance(d, dict) or not d.get("name"):
            continue
        kind = TOOL_KIND.get(tools.get(str(d["name"]), ""), "")
        cards.append({"kind": kind, "name": str(d["name"]), "type": TYPE.get(kind, ""), "action": "create",
                      "badge": "Sample", "words": str(d.get("line") or "")})
    return cards or None


def saw(sid: str, step: str, plan: dict | None, out: dict) -> None:
    """After one sample step (guided_app._sample_step), while the studio view is on: keep the shop's review file, the
    decisions of the sample's plan and, after its dry run, its cards. A step that answered an error keeps nothing."""
    from . import guided_studio as G
    if not G.on() or not sid or not isinstance(out, dict) or out.get("error"):
        return
    with G._LOCK:
        kept = dict(G.STUDIO.get(sid) or {})
        kept[KEY] = {"decisions": [dict(d) for d in (plan or {}).get("decisions") or [] if isinstance(d, dict)],
                     "cards": cards_of(out) if step == "dry_run" else None, "at": time.time()}
        G.STUDIO.put(sid, kept, time.time() + G.SESSION_TTL)


def drop(sid: str) -> None:
    """The person took a step on their own data: the map no longer shows the shop."""
    from . import guided_studio as G
    if not sid:
        return
    with G._LOCK:
        kept = G.STUDIO.get(sid)
        if isinstance(kept, dict) and KEY in kept:
            kept = {k: v for k, v in kept.items() if k != KEY}
            G.STUDIO.put(sid, kept, time.time() + G.SESSION_TTL)


def held(sid: str) -> dict | None:
    """The sample entry this session holds, or None."""
    from . import guided_studio as G
    got = (G.STUDIO.get(sid) or {}).get(KEY) if sid else None
    return got if isinstance(got, dict) else None


NOT_COUNTED = "proposed by the rules from the rows, not counted in the plan's check: it waits for your decision"


def review_of(decisions: list[dict] | None) -> dict:
    """The shop's review file as the sample's chat says it: the plan of guided_audit.sample_review (seed.py's shop,
    counted by start_flow._sample_counted) with the sample's one proposed link (demo_plan's suggestion, rule R5) as an
    item that waits for a decision, not counted, as the chat's Check says "6 links and 1 proposed". A decision made on
    the sample's Decide is laid over it. The plan's question about audit_log's key is left out: the chat's sample does not
    ask it ("1 needs you" is the link), so the map says what the chat says. Pure; no Fabric; made once per process."""
    import copy
    from .guided_studio import _decided
    with _MADE_LOCK:
        if not _MADE:
            _MADE.append(_made())
        rv = copy.deepcopy(_MADE[0])
    return _decided(rv, {"decisions": decisions or []})


_MADE: list[dict] = []
_MADE_LOCK = threading.Lock()


def _made() -> dict:
    from . import demo, review, start_flow
    from .guided_audit import SAMPLE_SOURCE
    from .infer import plan
    from .seed import schema
    sugg = [x for x in demo.demo_plan()["suggestions"] if isinstance(x.get("confirmed"), dict)]
    p = plan(schema("shop"), keys=demo.DEMO_KEYS, confirmed=[x["confirmed"] for x in sugg])
    rv = review.build(p, plan(schema("shop")), {"platform": "sample", **SAMPLE_SOURCE},
                      checks=start_flow._sample_counted(), checked_at="")
    ids = {f"rel:{x['table']}.{x['column']}>{x['target']}": x for x in sugg}
    for it in rv["items"]:
        if it["id"] in ids:
            ev = ids[it["id"]].get("evidence") or {}         # MAPCOUNT1: R5's count, the one the chat's Decide says
            it.update({"rule": "R5", "review": "open", "reason": "",
                       "check": {"status": "not_checked", "not_counted": NOT_COUNTED,
                                 "proposed": {k: int(ev.get(k) or 0) for k in ("rows_with_value", "matched")}}})
    for o in (rv.get("counts") or {}).get("open") or []:
        if o.get("id") in ids:
            o["reason"] = NOT_COUNTED
    if rv.get("open_questions"):
        n = len(rv["open_questions"])
        rv["open_questions"] = []
        c = rv.get("counts") or {}
        c["questions"] = 0
        c["sentence"] = str(c.get("sentence") or "").replace(
            f" The plan also asks {n} open question{'s' if n != 1 else ''}.", "")
    return rv


def state(kept: dict) -> dict:
    """The studio state of the sample shop (studio_state version 2), from the kept entry. Pure; no Fabric."""
    from . import studio_state as ss
    from .review import read as read_review
    rv = read_review(review_of(kept.get("decisions")))
    st = ss.build(ss.plan_of_review(rv), rv, version=2, product=PRODUCT, app_cards=kept.get("cards"), built=[],
                  verify=None, drift=None, preview=None, lineage_answer=None, lineage_readable=False,
                  source_plan=None, landing=None, requirements_readable=False)
    for s in st["stages"]:
        if s["id"] == "built" and s["status"] == "not_started":
            s["next"], s["why"] = None, BUILT_WHY
        elif s["id"] == "lineage" and s["status"] == "not_started":
            s["next"], s["why"] = None, LINEAGE_WHY
        ss.check_stage(s)
    st["sample"] = True
    log = st.pop("log", None)
    st.pop("state_id", None)
    st["state_id"] = "state-" + ss._digest(st)[:16]
    if log is not None:
        st["log"] = log
    return st
