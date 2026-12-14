"""VL2 (13 December 2026, experimental): the studio state, one versioned JSON per data product.

    build(plan, review, *, validation=None, requirements=None, dry_runs=None, lineage=None, preview_answers=None,
          log=None, product=None) -> dict

One file that holds what a person sees about one data product at one moment: the graph (tables, keys, relationships,
each with the rule that produced it and its counted check), the checks (the plan's one count), the open decisions, the
measures, the dry-run cards and a log. A page (VL5), a card in the client or the workload item can draw it; nothing in
it is computed by the page.

Read-only and pure. It runs no query and calls no Fabric API; it changes nothing anywhere. Every field comes from
something an existing engine already produced, and the logic stays there:

- graph and checks: the review file (`review.build`: keys, relationships, their rules, review status and check status;
  `counts.summary` through it) and the plan's graph (`graphs.edges` for each link's certainty, `graphs.counted_roles`
  for each table's role). The graph's format (`GRAPH_FORMAT`, nodes `source`/`table`/`item`, edges `relationship`/
  `builds_on`) is the one the GRAPH1 design names for `graph_export`; GRAPH1 is not built, so it can reuse this.
- open decisions: `review.open_decisions`, `review.why_decide`, `review.decision_evidence`, and the review's questions.
- measures: the semantic model draft's suggested measures (`semantic_model.draft`, the same summary create_semantic_model
  shows), and, when a requirements list was matched, `requirements_draft.draft`'s answer per requirement.
- dry-run cards: the creating tools' own dry-run answers, passed in (`dry_runs`); without them, the offline drafts
  (semantic model, ontology) marked `from: "draft"`, never as a dry run in Fabric.
- preview answers: a slot for VL3, empty unless the caller passes them; this module does not compute any.
- log: the review's check time and change list, then the caller's own entries in their order. No clock is read here.

The same inputs give the same bytes (`dumps`). `state_id` is a digest of everything except the log, so a new log entry
alone does not make a new state. Names, types, rules, decisions and counts only, never a row value.
"""
from __future__ import annotations

import hashlib
import json

from . import graphs as _graphs, review as _review
from .infer import Plan

FORMAT = "krusgraph-studio-state"
VERSION = 1
GRAPH_FORMAT = "krusgraph-graph"
GRAPH_VERSION = 1
SECTIONS = ("graph", "checks", "decisions", "measures", "dry_runs", "preview_answers", "log")
CARD_FIELDS = ("first", "gate", "layers_to", "error", "kind", "hint")


def _digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def dumps(state: dict) -> str:
    """The state as text: the same state, the same bytes."""
    return json.dumps(state, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


# ------------------------------------------------------------------ the graph ---------------------------------------

def graph(plan: Plan, review: dict, validation: dict | None = None, lineage: dict | None = None) -> dict:
    """Nodes and edges of the review's scope. Tables carry their key (columns, rule, review, check); relationships carry
    their rule, certainty, review and check. `lineage` (the lineage tool's answer) adds the items that build on them."""
    snap = review["snapshot"]
    items = {it["id"]: it for it in review["items"]}
    roles = _graphs.counted_roles(plan, validation)
    certain = {_review.rel_id(e["source"], e["columns"], e["target"]): e for e in _graphs.edges(plan, validation)}
    src = review.get("source") or {}
    source_id = f"source:{src.get('source') or src.get('platform') or 'source'}.{src.get('schema', '')}"
    nodes = [{"id": source_id, "type": "source", "platform": src.get("platform"), "schema": src.get("schema")}]
    for t in sorted(snap["tables"], key=str.lower):
        k = items.get(_review.key_id(t))
        node = {"id": f"table:{t}", "type": "table", "name": t, "role": roles.get(t), "columns": len(snap["tables"][t]["columns"]),
                "key": None if k is None else {"id": k["id"], "columns": k["columns"], "rule": k["rule"], "review": k["review"],
                                               "check": (k.get("check") or {}).get("status", "not_checked")}}
        if t in plan.keyless:
            node["keyless"] = True
        nodes.append(node)
    edges = []
    for it in review["items"]:
        if it["type"] != "relationship":
            continue
        e = certain.get(it["id"]) or {}
        c = it.get("check") or {}
        edge = {"id": it["id"], "type": "relationship", "from": f"table:{it['source']}", "to": f"table:{it['target']}",
                "columns": it["columns"], "target_columns": it["target_columns"], "rule": it["rule"],
                "certainty": e.get("certainty"), "review": it["review"], "check": c.get("status", "not_checked")}
        if "result" in c:
            edge["counted"] = c["result"]
        if _review.needs_decision(it):
            edge["open"] = True                               # drawn dashed: it waits for a person
        edges.append(edge)
    if lineage:
        seen = {n["id"] for n in nodes}
        for n in lineage.get("nodes") or []:
            if n.get("kind") != "table" and n["id"] not in seen:
                seen.add(n["id"])
                nodes.append({"id": n["id"], "type": "item", "kind": n.get("kind"), "name": n.get("name")})
        for e in lineage.get("edges") or []:
            edges.append({"id": f"{e['from']}>{e['to']}", "type": "builds_on", "from": e["from"], "to": e["to"],
                          "via": e.get("via"), "certain": bool(e.get("certain"))})
    return {"format": GRAPH_FORMAT, "version": GRAPH_VERSION, "nodes": nodes, "edges": edges}


# ------------------------------------------------------------------ checks and decisions ----------------------------

def checks(review: dict) -> dict:
    """The plan's one count as the review file holds it, with what was counted beyond the items."""
    c = review.get("counts") or {}
    out = {"keys": c.get("keys"), "links": c.get("links"), "sentence": c.get("sentence"), "open": c.get("open") or [],
           "checked_at": _checked_at(review)}
    if review.get("other_checks"):
        out["other"] = review["other_checks"]
    return out


def _checked_at(review: dict) -> str | None:
    at = sorted({(it.get("check") or {}).get("checked_at") for it in review["items"]} - {None, ""})
    return at[-1] if at else None


def decisions(review: dict) -> dict:
    """What waits for a person: the links review.needs_decision names (why, and the counted evidence), the plan's own
    questions, and the SAP findings still proposed. `made` lists the decisions already taken, with their reasons."""
    waiting = [{"id": it["id"], "rule": it["rule"], "review": it["review"], "check": (it.get("check") or {}).get("status"),
                "why": _review.why_decide(it), "evidence": _review.decision_evidence(it)} for it in _review.open_decisions(review)]
    made = [{"id": it["id"], "review": it["review"], "reason": it.get("reason", "")}
            for it in review["items"] if it["review"] in ("accepted", "rejected")
            and (it.get("reason") or it["rule"] not in ("K1", "confirmed"))]     # a K1 key or a confirmed link is accepted by being given
    out = {"open": waiting, "questions": review.get("open_questions") or [], "made": made}
    found = [f for f in review.get("findings") or [] if f.get("review") in ("proposed", "open")]
    if found:
        out["findings"] = [{k: f[k] for k in ("id", "rule", "review") if k in f} for f in found]
    return out


# ------------------------------------------------------------------ measures ----------------------------------------

def measures(plan: Plan, review: dict, validation: dict | None = None, requirements: dict | None = None) -> dict:
    """The measures the semantic model draft suggests (each with its reason), and the requirements' answers if given."""
    from . import semantic_model as _semantic_model
    src = review.get("source") or {}
    tables = review["scope"] if isinstance(review.get("scope"), list) else None
    info = {"platform": src.get("platform") or "lakehouse", "database": src.get("source") or "source", "schema": src.get("schema") or "dbo"}
    s = _semantic_model.draft(plan, info, tables=tables, validation=validation)["summary"]
    out = {"from": "semantic_model_draft",
           "suggested": [{k: m[k] for k in ("table", "name", "expression", "why") if k in m} for m in s.get("measures") or []]}
    if requirements:
        out["requirements"] = [{k: r[k] for k in ("id", "text", "state", "understood", "rule") if k in r}
                               for r in requirements.get("requirements") or []]
    return out


# ------------------------------------------------------------------ dry-run cards -----------------------------------

def card(tool: str, answer: dict) -> dict:
    """One creating tool's answer as a card: what it would do, and why it would wait. Never a token or a definition."""
    if answer.get("error"):
        state = "refused" if answer.get("kind") in ("consent", "no_access") else "error"
    elif answer.get("dry_run") is False:
        state = "created"
    else:
        state = "dry_run"
    out = {"tool": tool, "state": state}
    s = answer.get("summary") if isinstance(answer.get("summary"), dict) else {}
    counts = {k: v for k, v in sorted(s.items()) if isinstance(v, int) and not isinstance(v, bool)}
    if counts:
        out["counts"] = counts
    for f in CARD_FIELDS:
        if answer.get(f):
            out[f] = answer[f] if isinstance(answer[f], (str, int)) else json.loads(json.dumps(answer[f], default=str))
    return out


def draft_cards(plan: Plan, review: dict, validation: dict | None = None) -> list[dict]:
    """Without dry runs: what the offline drafts would build, marked as drafts (no Fabric call, no names checked)."""
    from . import ontology as _ontology, semantic_model as _semantic_model
    src = review.get("source") or {}
    tables = review["scope"] if isinstance(review.get("scope"), list) else None
    info = {"platform": src.get("platform") or "lakehouse", "database": src.get("source") or "source", "schema": src.get("schema") or "dbo"}
    model = _semantic_model.draft(plan, info, tables=tables, validation=validation)["summary"]
    onto = _ontology.summary(plan, tables, schema=src.get("schema") or None)
    return [{**card("create_semantic_model", {"summary": model}), "state": "draft", "from": "draft"},
            {**card("create_ontology", {"summary": onto}), "state": "draft", "from": "draft"}]


# ------------------------------------------------------------------ the log -----------------------------------------

def _log(review: dict, log: list[dict] | None) -> list[dict]:
    out = []
    at = _checked_at(review)
    if at:
        out.append({"at": at, "step": "check", "what": (review.get("counts") or {}).get("sentence") or "counted"})
    for c in (review.get("changes") or {}).get("list") or []:
        out.append({"step": "change", "version": c.get("version"), "id": c.get("id"), "what": c.get("type")})
    for e in log or []:
        out.append({k: e[k] for k in ("at", "step", "tool", "what", "result") if k in e})
    return out


# ------------------------------------------------------------------ the state ---------------------------------------

def build(plan: Plan, review: dict, *, validation: dict | None = None, requirements: dict | None = None,
          dry_runs: list[dict] | None = None, lineage: dict | None = None, preview_answers: list[dict] | None = None,
          log: list[dict] | None = None, product: str | None = None) -> dict:
    """The studio state of one data product. `review`: review.build's file for `plan` (with its checks when counted).
    `dry_runs`: [{"tool": "create_semantic_model", "answer": {...}}] as the creating tools answered. `product`: a
    name for the data product; the review's plan id otherwise. Nothing is written or sent."""
    review = _review.read(review)
    body = {
        "graph": graph(plan, review, validation, lineage),
        "checks": checks(review),
        "decisions": decisions(review),
        "measures": measures(plan, review, validation, requirements),
        "dry_runs": ([card(d["tool"], d.get("answer") or {}) for d in dry_runs] if dry_runs is not None
                     else draft_cards(plan, review, validation)),
        "preview_answers": {"status": "given" if preview_answers else "not_computed", "items": list(preview_answers or []),
                            "note": "Filled by the preview answers (VL3) when they run; empty here."},
    }
    state = {"format": FORMAT, "version": VERSION, "experimental": True, "read_only": True,
             "product": {"id": product or review["plan_id"], "plan_id": review["plan_id"], "source": review.get("source"),
                         "schema_fingerprint": review.get("schema_fingerprint"), "scope": review.get("scope")},
             **body}
    state["state_id"] = "state-" + _digest(state)[:16]
    state["log"] = _log(review, log)
    return state


def read(raw) -> dict:
    """A studio state passed back (text or object), checked: this format, a version this server reads, every section."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as e:
            raise ValueError(f"The studio state is not valid JSON: {e.msg} at line {e.lineno}.") from None
    if not isinstance(raw, dict) or raw.get("format") != FORMAT:
        raise ValueError(f"This is not a {FORMAT} file.")
    if not isinstance(raw.get("version"), int) or raw["version"] > VERSION:
        raise ValueError(f"Studio state version {raw.get('version')!r} is newer than this server reads ({VERSION}).")
    missing = [s for s in SECTIONS if s not in raw]
    if missing:
        raise ValueError(f"The studio state has no {', '.join(missing)}.")
    return raw
