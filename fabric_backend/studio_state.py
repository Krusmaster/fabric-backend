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

VL4a (14 December 2026, experimental): version 2, additive. `build(..., version=2)` keeps every version 1 section as it
is and adds `stages` (the seven stages of the studio view, each with its state in words, its line of counts and its one
next step, or none and why), `built` (what Create answered), `verify` (verify_build's read-back per item), `drift` (what
changed in the source since the plan, and the link checks that no longer hold), `source_plan` (IN2/IN3's objects and
requirements), each key's counted numbers, the rule of each key and link in words, the personal-data columns by name
(never a value) and, for AP2's dry-run cards, a reference and a digest of the definition in place of its text. Version 1
stays the default and its bytes do not change; `read` takes both. The stages are fixed rules over the other sections:
no call, no clock, no AI model, and every `next.action` is one of NEXT_ACTIONS.
"""
from __future__ import annotations

import hashlib
import json
import re

from . import graphs as _graphs, review as _review, studio_counts as _studio_counts
from .infer import Plan

FORMAT = "krusgraph-studio-state"
VERSION = 2                                       # the newest version this server reads and builds
VERSIONS = (1, 2)
GRAPH_FORMAT = "krusgraph-graph"
GRAPH_VERSION = 1
SECTIONS = ("graph", "checks", "decisions", "measures", "dry_runs", "preview_answers", "log")
SECTIONS_V2 = SECTIONS + ("stages", "built", "verify", "drift", "source_plan")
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
    apart = {x["id"]: x for x in _studio_counts.apart(review)}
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
        if it["id"] in apart:                                 # MAPCOUNT1: proposed apart from the check, a decision
            edge["decision"] = {k: apart[it["id"]][k] for k in ("state", "said", "count")}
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
    counted = _studio_counts.links(review)                 # MAPCOUNT1: a link to decide is said apart, as the chat does
    if counted is not None:
        out["links_counted"] = counted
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
          log: list[dict] | None = None, product: str | None = None, version: int = 1,
          app_cards: list[dict] | None = None, built: list[dict] | None = None, verify: dict | None = None,
          drift: dict | None = None, source_plan: dict | None = None, preview: dict | None = None,
          lineage_answer: dict | None = None, lineage_readable: bool = False, landing: dict | None = None,
          requirements_readable: bool = False) -> dict:
    """The studio state of one data product. `review`: review.build's file for `plan` (with its checks when counted).
    `dry_runs`: [{"tool": "create_semantic_model", "answer": {...}}] as the creating tools answered. `product`: a
    name for the data product; the review's plan id otherwise. Nothing is written or sent.

    version=2 (VL4a) adds the sections the module's docstring names from these inputs, all optional: `app_cards`, AP2's
    dry-run cards (guided_build.card) in place of `dry_runs`; `built`, the items Create made ({id, name, type, output,
    workspace}); `verify`, workload_api.run_verify's answer; `drift`, a snapshot_diff (the review's since_previous
    otherwise); `source_plan`, source_plan.build or fulfil's answer. VL4f: `preview`, VL3's preview_answers from AP2's
    dry run (labels dropped, preview_section); `lineage_answer`, the lineage tool's graph answer read in the view (or its
    error); `lineage_readable`, whether the caller can read lineage itself (the view's Read lineage). VL4h: `landing`,
    IN5's landing drafts for `source_plan` (text to copy); `requirements_readable`, whether the view takes a pasted list."""
    if version not in VERSIONS:
        raise ValueError(f"Studio state version {version!r} is not one this server builds {VERSIONS}.")
    if version == 2:
        return _build_v2(plan, review, validation=validation, requirements=requirements, dry_runs=dry_runs,
                               lineage=lineage, preview_answers=preview_answers, log=log, product=product,
                               app_cards=app_cards, built=built, verify=verify, drift=drift, source_plan=source_plan,
                               preview=preview, lineage_answer=lineage_answer, lineage_readable=lineage_readable,
                               landing=landing, requirements_readable=requirements_readable)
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
    state = {"format": FORMAT, "version": 1, "experimental": True, "read_only": True,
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
    missing = [s for s in (SECTIONS_V2 if raw["version"] >= 2 else SECTIONS) if s not in raw]
    if missing:
        raise ValueError(f"The studio state has no {', '.join(missing)}.")
    return raw


# ------------------------------------------------------------------ version 2 (VL4a) --------------------------------

# AP2's card kinds (guided_build.OUTPUTS, and the workload's graphql and ontology) as the MCP tools that make them (gap G9)
KIND_TOOL = {"silver_notebook": "create_silver_notebook", "gold_views": "create_gold_views", "pipeline": "create_pipeline",
             "semantic_model": "create_semantic_model", "report": "create_report", "data_agent": "create_data_agent",
             "graphql": "create_backend", "ontology": "create_ontology"}
# verify_build's kinds (workload_api.VERIFY_KIND's values) as AP2's kinds; what is not here is not read back today
VERIFY_KINDS = {"semantic_model": "semantic_model", "report": "report", "pipeline": "pipeline", "api": "graphql",
                "ontology": "ontology"}
NOT_READ_BACK = {"data_agent": "verify_build does not read a data agent back today",
                 "silver_notebook": "read back with the pipeline, whose update writes it",
                 "gold_views": "read back with the pipeline, whose update writes it"}
WRITES = ("create", "update")                    # guided_build.WRITES: the actions Create carries out
STAGES = (("source", "Source"), ("plan", "Plan"), ("decisions", "Decisions"), ("dry_runs", "Dry runs"),
          ("built", "Built items"), ("read_back", "Read-back"), ("lineage", "Lineage"))
# The states of a node (design VL4, 2.4): a mark (decoration only) and the word that carries the meaning
STATUS = {"not_started": ("○", "Not started"), "proposed": ("◐", "Proposed, not counted"),
          "checked": ("✓", "Checked"), "failed": ("✗", "Failed"), "waits": ("?", "Waits for you"),
          "dry_run_ready": ("▷", "Dry run ready"), "built": ("■", "Built"),
          "verified": ("✓✓", "Read back as the dry run"), "drift": ("△", "Differs"),
          "needs_permission": ("!", "Needs a permission"), "started": ("…", "Started")}
# The next steps a stage may name (design VL4, 3.1): a closed list. `writes` is a hint for the page's dialog; the
# server that runs the step never trusts it. VL4c draws them as text only; VL4d makes them buttons.
NEXT_ACTIONS = {"choose_data": False, "check": False, "decide": False, "dry_run": False, "create": True,
                "choose_update": False, "verify": False, "update_in_place": True, "recheck": False,
                "refresh_model": True, "run_pipeline": True, "read_lineage": False}
NOT_IN_APP = "Not offered in /app yet: {what}."
# APPGAP2 (d9): a first-time visitor does not know what an MCP client is; the words say what it is for them
ASSISTANT = "your own AI assistant with Krusgraph added as a connector (an MCP client)"
# APPGAP2 (d8): the source stage without a requirements list names what to do next in /app, and where a list is read
NO_REQUIREMENTS = ("Not needed for the next step: go on in the chat. A requirements list is not read in /app yet; to "
                   "check one against the source, give it to " + ASSISTANT + ", whose source plan reads it.")
SAP_PACK_WORDS = "Krusgraph's list of known SAP keys and links (the SAP pack)"


def rule_words(rule: str | None) -> str:
    """The rule in words: the engine's own (infer.RULES, start_flow.RULE_WORDS), the SAP pack, a person's confirmation."""
    from .infer import RULES
    if not rule:
        return ""
    if rule == "SAP pack":
        return SAP_PACK_WORDS
    if rule == "confirmed":
        return "a link a person confirmed"
    return str(RULES.get(rule) or "").replace("`", "")


def _next(action: str, label: str) -> dict:
    assert action in NEXT_ACTIONS, action
    return {"action": action, "label": label, "writes": NEXT_ACTIONS[action]}


def _stage(sid: str, status: str, line: str, nxt: dict | None = None, why: str = "", reason: str = "") -> dict:
    n = [s for s, _ in STAGES].index(sid) + 1
    mark, word = STATUS[status]
    out = {"id": sid, "n": n, "of": len(STAGES), "name": dict(STAGES)[sid], "status": status, "word": word, "mark": mark,
           "line": line, "next": nxt}
    if nxt is None:
        out["why"] = why or "Nothing to do here now."
    if reason:
        out["reason"] = reason
    return out


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def app_card(c: dict) -> dict:
    """One of AP2's dry-run cards (guided_build.card) as a studio card: the tool, what it would do and why, and a
    reference and digest of the definition in place of its text (fetched from the same session's dry run)."""
    kind = str(c.get("kind") or "")
    action = str(c.get("action") or "")
    state = {"refuse": "refused", "error": "error", "started": "started", "capacity": "error"}.get(action, "dry_run")
    if c.get("consent"):
        state = "refused"
    out = {"tool": KIND_TOOL.get(kind, kind), "kind": kind, "name": c.get("name"), "type": c.get("type"), "state": state,
           "action": action, "badge": str(c.get("badge") or ""), "words": str(c.get("words") or "")}
    if c.get("definition"):
        text = str(c["definition"])
        out["ref"] = {"id": f"def:{kind}", "digest": hashlib.sha256(text.encode()).hexdigest()[:16], "chars": len(text)}
    if c.get("consent"):
        out["consent"] = {k: c["consent"][k] for k in ("error", "hint", "scope", "steps") if c["consent"].get(k)}
    if c.get("steps"):
        out["steps"] = [str(s) for s in c["steps"]][:6]
    return out


def built_items(created: list[dict] | None) -> list[dict]:
    """What Create answered, one entry per item (the latest of each id): kind, name, Fabric type, portal path."""
    out, seen = [], set()
    for c in created or []:
        if not isinstance(c, dict) or not c.get("name"):
            continue
        key = str(c.get("id") or c.get("name")).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append({k: c[k] for k in ("output", "name", "type", "action", "at", "url") if c.get(k)})
    return out


def verify_section(answer: dict | None, built: list[dict]) -> dict:
    """verify_build's read-back (workload_api.run_verify) per item: as the dry run, differs (with what), or not checked
    (with why); the built items it does not read back are said so. Checked by rules, not by AI."""
    if not answer:
        return {"status": "not_read", "checked_by": "rules", "items": []}
    if answer.get("error"):
        return {"status": "error", "checked_by": "rules", "items": [],
                **{k: str(answer[k])[:400] for k in ("error", "kind", "hint") if answer.get(k)}}
    items = []
    for ln in answer.get("lines") or []:
        if not isinstance(ln, dict):
            continue
        x = {"item": ln.get("item"), "kind": VERIFY_KINDS.get(str(ln.get("kind")), ln.get("kind")),
             "state": str(ln.get("state") or ""), "said": str(ln.get("said") or "")}
        diffs = [str(d.get("said")) for d in ln.get("differences") or [] if isinstance(d, dict) and d.get("said")]
        if diffs:
            x["differences"] = diffs[:10]
            x["differences_total"] = int(ln.get("differences_total") or len(diffs))
        if isinstance(ln.get("fix"), dict) and ln["fix"].get("action"):
            x["fix"] = ln["fix"]["action"]
        items.append(x)
    read = {str(x["item"]).lower() for x in items}
    for b in built:
        kind = b.get("output")
        if kind in NOT_READ_BACK and str(b.get("name")).lower() not in read and b.get("type") != "Notebook":
            items.append({"item": b.get("name"), "kind": kind, "state": "not checked", "said": NOT_READ_BACK[kind]})
    counts = {s.replace(" ", "_"): sum(1 for x in items if x["state"] == s) for s in ("verified", "differs", "not checked")}
    return {"status": "read", "checked_by": "rules", "items": items, "counts": counts,
            "summary": str(answer.get("summary") or "")}


def drift_section(review: dict, drift: dict | None, edges: list[dict]) -> dict:
    """What changed in the source since the plan (drift.snapshot_diff, or the review's since_previous) and the link
    checks that no longer hold. Names and counts only."""
    d = drift if drift is not None else ((review.get("since_previous") or {}).get("changes"))
    failing = [e["id"] for e in edges if e.get("type") == "relationship" and e.get("check") == "failed"]
    if not d or d.get("first_run"):
        return {"status": "not_read" if not d else "first_run", "changes": {}, "links_failing": failing}
    keys = ("tables_added", "tables_removed", "columns_added", "columns_removed", "types_changed", "keys_changed",
            "relationships_added", "relationships_removed")
    changes = {k: d[k] for k in keys if d.get(k)}
    return {"status": "changed" if changes else "unchanged", "changes": changes, "links_failing": failing}


SOURCE_PLAN_SCOPE = ("The word lists cover SAP order-to-cash only: a requirement outside it gets a question, never an "
                     "invented object.")


def landing_section(d: dict | None) -> dict | None:
    """IN5's landing drafts (source_landing.drafts) as text to copy: what to land, each object's load type, key,
    columns and why, and the checklist. Drafts, not run: nothing here runs them. None without drafts. Pure."""
    if not isinstance(d, dict):
        return None
    if not d.get("applies"):
        return {"applies": False, "why": str(d.get("why") or ""), "text": ""}
    lines = [str(d.get("summary") or ""), f"State: {d.get('state')}. {d.get('runs_it')}", ""]
    for t in (d.get("table_list") or {}).get("tables") or []:
        role = t.get("role") or ""
        lines.append(f"{t.get('object')} ({role}{', optional' if t.get('optional') else ''}, {t.get('status')}): "
                     f"load {str(t.get('load') or '').replace('_', ' ')}; key {', '.join(t.get('keyColumns') or []) or 'none'}; "
                     f"columns {', '.join(t.get('columns') or [])}. {t.get('why') or ''}".rstrip())
    steps = (d.get("datasphere_replication_flow") or {}).get("checklist") or []
    if steps:
        lines += ["", "Checklist (SAP Datasphere replication flow into ADLS Gen2):"]
        lines += [f"{x.get('step')}. {x.get('what')}: {x.get('do')}" for x in steps if isinstance(x, dict)]
    return {"applies": True, "summary": str(d.get("summary") or ""), "text": "\n".join(lines).strip()}


def source_plan_section(sp: dict | None, landing: dict | None = None) -> dict:
    """IN2/IN3's source plan as the Source stage shows it: per object landed, partial (missing columns named) or
    missing; per requirement ready, blocked (each gap named), not counted or a question. Names only."""
    if not sp:
        return {"status": "not_given", "objects": [], "requirements": []}
    ful = sp.get("fulfilment") or {}
    objects = [{"id": o.get("id"), "status": o.get("status"), "found_as": o.get("found_as"),
                "missing_columns": list(o.get("missing_columns") or []),
                "personal": [{"column": p.get("column"), "rule": p.get("rule")} for p in o.get("personal") or []]}
               for o in sp.get("objects") or [] if isinstance(o, dict)]
    if ful.get("checked"):
        reqs = [{k: r[k] for k in ("id", "state", "needs", "blocked_by", "warnings") if k in r} for r in ful.get("requirements") or []]
    else:
        reqs = [{"id": r.get("id"), "state": "not_counted", "text": r.get("text"),
                 **({"understood": r["understood"]} if "understood" in r else {}),
                 **({"needs": list(r["needs"] or [])} if "needs" in r else {})} for r in sp.get("requirements") or []
                if isinstance(r, dict)]
    out = {"status": "counted" if ful.get("checked") else "names_only", "objects": objects, "requirements": reqs,
           "questions": [q.get("question") for q in sp.get("questions") or [] if isinstance(q, dict)]}
    if ful.get("summary"):
        out["summary"] = ful["summary"]
    if landing is not None:                                 # VL4h: read in the view from a pasted list
        out["scope"] = SOURCE_PLAN_SCOPE
        out["source_system"] = str((sp.get("source_system") or {}).get("kind") or "unknown")
        lt = landing_section(landing)
        if lt is not None:
            out["landing"] = lt
    return out


def personal_columns(plan: Plan, review: dict) -> dict[str, list[dict]]:
    """{table: [{column, rule}]} for the columns privacy.py flags by name, pack list or catalog tag. Never a value."""
    from . import privacy
    tables = list((review.get("snapshot") or {}).get("tables") or {})
    out: dict[str, list[dict]] = {}
    for (t, c), f in sorted(privacy.personal_columns(plan.schema, tables).items()):
        out.setdefault(t, []).append({"column": c, "rule": f.get("rule")})
    return out


def _counted(n: dict | None) -> dict:
    return n or {}


_PACK = re.compile(r", \d+ (the .+ lists|other joins) with a condition\)$")
_SAID = {"fails": ("fails", "fail"), "no_rows": ("has no rows to check", "have no rows to check"),
         "not_counted": ("not counted", "not counted")}


def _links_part(name: str, total: int, opn: list[dict]) -> dict:
    holds = total - len(opn)
    parts = [f"{holds} of {total} {'holds' if total == 1 else 'hold'}"]
    out = {"name": name, "total": total, "holds": holds}
    for st, (one, many) in _SAID.items():
        n = sum(1 for x in opn if x.get("state") == st)
        out[st] = n
        if n:
            parts.append(f"{n} {one if n == 1 else many}")
    return {**out, "said": ", ".join(parts)}


def link_parts(links: dict, opn: list[dict]) -> list[dict]:
    """APFIX1: the links said in two parts when a pack lists joins with a condition (else []): the plan's own links,
    then the pack's joins, each {"name", "total", "holds", "fails", "no_rows", "not_counted", "said"} with the open items of its kind as counts.summary set
    them (no count of its own). The Plan stage's line and the map's "What was counted" both say these words."""
    ext = int(links.get("extended") or 0)
    if not links.get("total") or not ext:
        return []
    m = _PACK.search(str(links.get("sentence") or ""))
    pack = ("Joins " + m.group(1)) if m and m.group(1).startswith("the ") else "Other joins"
    out = []
    if links.get("in_plan"):
        out.append(_links_part("Links in the plan", int(links.get("in_plan") or 0), [x for x in opn if x.get("kind") == "link"]))
    out.append(_links_part(f"{pack} with a condition", ext, [x for x in opn if x.get("kind") == "extended link"]))
    return out


def links_line(links: dict, opn: list[dict]) -> str:
    """APPOL2: the Plan stage's links, the plan's own apart from the joins a pack lists with a condition. The chat's
    "24 links, 40 of 41 checks hold" counts the review file's keys and the plan's links; counts.summary's "Links 32 of
    34 hold" adds the pack's conditional joins, so the map says each count with what it counts (a total and the
    open items of each kind, as counts.summary set them; no count of its own)."""
    if not links.get("total"):
        return f"Links {links.get('sentence') or 'not counted'}."
    parts = link_parts(links, opn)
    if not parts:
        return f"Links {links.get('sentence')}."
    return " ".join(f"{x['name']}: {x['said']}." for x in parts)


def built_line(built: list[dict], cards: list[dict]) -> str:
    """APPOL2: "9 items built" read against the dry run's "8 items" and verify_build's "8 items": Create also makes items
    the dry run's cards do not list (a pipeline's check notebook), so the line names them: "9 items built: 8 the dry run
    listed, and demo_lh_pipeline_check"."""
    shown = {str(c.get("name") or "").lower() for c in cards}
    extra = [str(b["name"]) for b in built if str(b.get("name") or "").lower() not in shown]
    line = f"{_plural(len(built), 'item')} built"
    if extra and len(extra) < len(built):
        line += (f": {len(built) - len(extra)} the dry run listed, and {', '.join(extra[:3])}"
                 + (f" and {len(extra) - 3} more" if len(extra) > 3 else ""))
    return line


def stages(state: dict) -> list[dict]:
    """The seven stages, by fixed rules over the other sections (design VL4, 2.4 and 3.1). Pure."""
    has_plan = bool(state["graph"]["nodes"])
    chk = state["checks"]
    keys, links = _counted(chk.get("keys")), _counted(chk.get("links"))
    out = []
    # 1 Source
    tables = [n for n in state["graph"]["nodes"] if n["type"] == "table"]
    sp = state["source_plan"]
    drift = state["drift"]
    if not has_plan:
        out.append(_stage("source", "not_started", "Nothing read yet", _next("choose_data", "Choose the data")))
    else:
        line = f"{_plural(len(tables), 'table')} read"
        status, reason = "checked", ""
        if sp["status"] != "not_given":
            miss = [o["id"] for o in sp["objects"] if o["status"] == "missing"]
            part = [o["id"] for o in sp["objects"] if o["status"] == "partial"]
            landed = sum(1 for o in sp["objects"] if o["status"] == "landed")
            line = f"{landed} of {len(sp['objects'])} objects landed"
            if miss or part:
                status = "failed"
                reason = "; ".join(x for x in (f"missing: {', '.join(miss)}" if miss else "",
                                               f"partial: {', '.join(part)}" if part else "") if x)
        src = {k: v for k, v in drift["changes"].items() if k.startswith(("tables_", "columns_", "types_"))}
        if src and status != "failed":
            status = "drift"
            said = ", ".join(f"{_plural(len(v), k.split('_')[0][:-1])} {k.split('_')[1]}" for k, v in src.items())
            line += ". Source: " + said
            reason = f"the source differs from the plan: {said}"
        out.append(_stage("source", status, line, None, why=(
            ("Paste a requirements list under this stage: the source plan says which source objects it needs."
             if state.get("requirements_readable") else
             NO_REQUIREMENTS)
            if sp["status"] == "not_given" else "The source plan is read; land what is missing in Fabric."),
                          reason=reason))
    # 2 Plan
    if not has_plan:
        out.append(_stage("plan", "not_started", "Nothing read yet", None, why="Choose the data first."))
    else:
        line = f"Keys {keys.get('sentence') or 'not counted'}. {links_line(links, chk.get('open') or [])}"
        if chk.get("links_counted"):                       # MAPCOUNT1: the links the check counted, the rest said apart
            line = f"Keys {keys.get('sentence') or 'not counted'}. Links {chk['links_counted']['sentence']}."
        total = (keys.get("total") or 0) + (links.get("total") or 0)
        counted = total - (keys.get("not_counted") or 0) - (links.get("not_counted") or 0)
        fails = (keys.get("fails") or 0) + (links.get("fails") or 0)
        if drift["links_failing"] and drift["status"] == "changed":
            out.append(_stage("plan", "drift", line, _next("recheck", "Re-check the links"),
                              reason=f"{_plural(len(drift['links_failing']), 'link')} no longer hold since the plan"))
        elif fails:
            out.append(_stage("plan", "failed", line, _next("check", "Count again"),
                              reason=f"{_plural(keys.get('fails') or 0, 'key')} and {_plural(links.get('fails') or 0, 'link')} fail when counted against the rows"))
        elif total and not counted:
            out.append(_stage("plan", "proposed", f"{_plural(keys.get('total') or 0, 'key')} and "
                              f"{_plural(links.get('total') or 0, 'link')} proposed by rules", _next("check", "Count keys and links")))
        else:
            out.append(_stage("plan", "checked", line, _next("check", "Count again")))
    # 3 Decisions
    dec = state["decisions"]
    waiting = len(dec["open"]) + len(dec["questions"])
    if not has_plan:
        out.append(_stage("decisions", "not_started", "Nothing read yet", None, why="Choose the data first."))
    elif waiting:
        out.append(_stage("decisions", "waits", f"{waiting} wait{'s' if waiting == 1 else ''} for you. "
                          f"{len(dec['made'])} decided.", _next("decide", f"Decide {waiting}")))
    else:
        out.append(_stage("decisions", "checked", f"Nothing waits for you. {len(dec['made'])} decided.", None,
                          why="Nothing waits for a decision."))
    # 4 Dry runs
    cards = [c for c in state["dry_runs"] if c.get("state") != "draft"]
    writes = [c for c in cards if c.get("action") in WRITES]
    if not cards:
        out.append(_stage("dry_runs", "not_started", "No dry run yet" if has_plan else "Nothing read yet",
                          _next("dry_run", "Run the dry run") if has_plan else None, why="Choose the data first."))
    else:
        refused = [c for c in cards if c["state"] == "refused"]
        errors = [c for c in cards if c["state"] == "error"]
        choose = [c for c in cards if c.get("action") == "choose"]
        new = sum(1 for c in cards if c.get("action") == "create")
        same = sum(1 for c in cards if c.get("action") == "skip")
        line = f"{_plural(len(cards), 'item')}, {new} new" + (f", {same} already built" if same else "")
        if refused:
            out.append(_stage("dry_runs", "needs_permission", line, _next("dry_run", "Run the dry run again"),
                              reason="; ".join(f"{c['name']}: {(c.get('consent') or {}).get('error') or c.get('words')}" for c in refused)))
        elif errors:
            out.append(_stage("dry_runs", "failed", line, _next("dry_run", "Run the dry run again"),
                              reason="; ".join(f"{c['name']}: {c.get('words') or 'not written'}" for c in errors)))
        elif choose:
            out.append(_stage("dry_runs", "waits", line + f". {len(choose)} wait{'s' if len(choose) == 1 else ''} for your choice",
                              _next("choose_update", "Choose: update in place or a new name")))
        else:
            out.append(_stage("dry_runs", "dry_run_ready", line, _next("dry_run", "Run the dry run again")))
    # 5 Built items
    built = state["built"]
    ver = state["verify"]
    fixes = [x.get("fix") for x in ver["items"] if x.get("fix")]
    started = [c for c in cards if c.get("action") == "started"]
    if started:
        out.append(_stage("built", "started", f"{_plural(len(started), 'item')}: sent once; Fabric is still working on it.",
                          None, why="Fabric is still working on it."))
    elif not built:
        nxt = _next("create", f"Create {_plural(len(writes), 'item')}…") if writes else None
        out.append(_stage("built", "not_started", "Nothing built in this session", nxt,
                          why="Run a dry run first: Create writes only what a dry run showed."))
    else:
        nxt = (_next("refresh_model", "Refresh the model once") if "refresh_model" in fixes else
               _next("run_pipeline", "Run the pipeline once") if "run_pipeline" in fixes else
               _next("create", f"Create {_plural(len(writes), 'item')}…") if writes else None)
        out.append(_stage("built", "built", built_line(built, cards), nxt, why="Everything the dry run showed is built."))
    # 6 Read-back
    c = ver.get("counts") or {}
    if not built:
        out.append(_stage("read_back", "not_started", "Nothing built yet", None, why="Nothing is built yet, so nothing is read back."))
    elif ver["status"] == "error":
        out.append(_stage("read_back", "failed", "Not read back", _next("verify", "Read back again"),
                          reason=ver.get("error") or "verify_build answered an error"))
    elif ver["status"] != "read":
        out.append(_stage("read_back", "built", f"{_plural(len(built), 'item')} built, not read back yet",
                          _next("verify", "Read back what was built")))
    elif c.get("differs"):
        differ = [str(x["item"]) for x in ver["items"] if x["state"] == "differs"]
        out.append(_stage("read_back", "drift", f"{c['differs']} of {len(ver['items'])} differ: {', '.join(differ)}",
                          _next("update_in_place", "Update the build in place"),
                          reason="verify_build found " + ", ".join(differ) + " different from the dry run"))
    else:
        line = f"{c.get('verified', 0)} of {len(ver['items'])} read back as the dry run"
        if c.get("not_checked"):
            line += f"; {c['not_checked']} not read back"
        out.append(_stage("read_back", "verified" if c.get("verified") else "built", line, _next("verify", "Read back again")))
    # 7 Lineage
    items = [n for n in state["graph"]["nodes"] if n["type"] == "item"]
    lin = state.get("lineage")
    if lin is not None and has_plan:                       # VL4f: read in the view, with the person's own sign-in
        again = _next("read_lineage", "Read lineage again")
        if lin["status"] == "error":
            out.append(_stage("lineage", "failed", "Not read", again, reason=lin.get("error") or "the lineage tool answered an error"))
        elif items:
            uses = [e for e in state["graph"]["edges"] if e["type"] == "builds_on"]
            line = f"{_plural(len(items), 'item')} build on {_plural(len({e['from'] for e in uses}), 'table')}"
            out.append(_stage("lineage", "checked", line + (f"; {_plural(lin['skipped'], 'item')} could not be read" if lin["skipped"] else ""), again))
        else:
            out.append(_stage("lineage", "checked", "Nothing in the workspace builds on these tables yet"
                              + (f"; {_plural(lin['skipped'], 'item')} could not be read" if lin["skipped"] else ""), again))
    elif items:
        uses = [e for e in state["graph"]["edges"] if e["type"] == "builds_on"]
        out.append(_stage("lineage", "checked", f"{_plural(len(items), 'item')} build on {_plural(len({e['from'] for e in uses}), 'table')}",
                          None, why=NOT_IN_APP.format(what="lineage is read again by the lineage tool in " + ASSISTANT)))
    elif has_plan and state.get("lineage_readable"):
        out.append(_stage("lineage", "not_started", "Not read yet", _next("read_lineage", "Read lineage")))
    else:
        out.append(_stage("lineage", "not_started", "Not read yet", None, why=NOT_IN_APP.format(what="lineage is read by the lineage tool in " + ASSISTANT)))
    for s in out:
        check_stage(s)
    return out


# ------------------------------------------------------------------ preview answers and lineage (VL4f) ---------------

PREVIEW_KEEP = ("measure", "table", "form", "grouped_by")


def preview_section(answer: dict | None) -> dict:
    """VL3's preview answers (create_semantic_model's dry run with preview=true) as the state keeps them: one number
    per measure with its row count, the relationship path with each step's rule, and the fan-out verdict. Group labels
    are never kept (design VL4, decision 6: numbers only): the top groups, the rest and the labels are dropped here, so
    no value a row holds is in the state, whatever KRUSGRAPH_NO_ROW_VALUES says. Pure."""
    note = "Filled by the preview answers (VL3) of this session's dry run; none yet."
    if not isinstance(answer, dict) or not isinstance(answer.get("answers"), list):
        return {"status": "not_computed", "items": [], "note": note}
    items = []
    for a in answer["answers"]:
        if not isinstance(a, dict):
            continue
        got = a.get("answer") if isinstance(a.get("answer"), dict) else {}
        fo = a.get("fan_out") if isinstance(a.get("fan_out"), dict) else {}
        it = {k: a[k] for k in PREVIEW_KEEP if a.get(k) is not None}
        if isinstance(it.get("grouped_by"), dict):           # the column it would group by is a name; no label is kept
            it["grouped_by"] = {k: v for k, v in it["grouped_by"].items() if k in ("column", "table", "why", "rule")}
        it["rows"], it["value"] = got.get("rows"), got.get("value")
        it["said"] = str(a.get("said") or got.get("said") or "")
        it["path"] = [{"from": x.get("from"), "to": x.get("to"), "rule": x.get("rule"), "rule_words": rule_words(x.get("rule"))}
                      for x in a.get("path") or [] if isinstance(x, dict)]
        it["fan_out"] = {"verdict": fo.get("verdict"), "joins": [{"join": j.get("join"), "verdict": j.get("verdict")}
                                                               for j in fo.get("joins") or [] if isinstance(j, dict)]}
        trap = fo.get("trap") if isinstance(fo.get("trap"), dict) else None
        if trap:
            it["fan_out"]["trap"] = str(trap.get("said") or "")
        items.append(it)
    return {"status": "given", "mode": answer.get("mode"), "said": answer.get("said"), "rules": list(answer.get("rules") or []),
            "items": items,
            "not_previewed": [{"measure": x.get("measure"), "why": x.get("why")} for x in answer.get("not_previewed") or []
                              if isinstance(x, dict)],
            "excluded_columns": [{"column": x.get("column"), "rule": x.get("rule"), "why": x.get("why")}
                                 for x in answer.get("excluded_columns") or [] if isinstance(x, dict)],
            "labels": "left out: the view shows numbers only, never a group's label"}


def lineage_section(answer: dict | None) -> dict | None:
    """The lineage tool's graph answer as the state keeps it: nodes and edges (object names, never a row), the items
    that could not be read and the tables nothing uses. None when lineage was not read in this session. Pure."""
    if not isinstance(answer, dict):
        return None
    if answer.get("error"):
        return {"status": "error", "error": str(answer.get("error"))[:400], "kind": answer.get("kind")}
    return {"status": "read", "nodes": [{"id": n.get("id"), "kind": n.get("kind"), "name": n.get("name")}
                                        for n in answer.get("nodes") or [] if isinstance(n, dict) and n.get("id")],
            "edges": [{"from": e.get("from"), "to": e.get("to"), "via": e.get("via"), "certain": bool(e.get("certain"))}
                      for e in answer.get("edges") or [] if isinstance(e, dict) and e.get("from") and e.get("to")],
            "skipped": sk if isinstance(sk := answer.get("skipped"), int) else len(sk or []), "unused_tables": list(answer.get("unused_tables") or []),
            "summary": str(answer.get("summary") or "")}


def check_stage(s: dict) -> None:
    """A stage the page may draw: a known state, a word, and a failed or differing stage always with its reason."""
    if s.get("status") not in STATUS:
        raise ValueError(f"Stage {s.get('id')!r} has an unknown state {s.get('status')!r}.")
    if s["status"] in ("failed", "drift", "needs_permission") and not s.get("reason"):
        raise ValueError(f"Stage {s['id']!r} is {s['status']} without a reason.")
    nxt = s.get("next")
    if nxt is not None and (nxt.get("action") not in NEXT_ACTIONS or nxt.get("writes") != NEXT_ACTIONS[nxt["action"]]):
        raise ValueError(f"Stage {s['id']!r} names a next step that is not on the closed list: {nxt.get('action')!r}.")


def _build_v2(plan: Plan, review: dict, *, validation, requirements, dry_runs, lineage, preview_answers, log, product,
              app_cards, built, verify, drift, source_plan, preview=None, lineage_answer=None,
              lineage_readable=False, landing=None, requirements_readable=False) -> dict:
    if lineage is None and isinstance(lineage_answer, dict) and not lineage_answer.get("error"):
        lineage = lineage_answer
    state = build(plan, review, validation=validation, requirements=requirements, dry_runs=dry_runs, lineage=lineage,
                  preview_answers=preview_answers, product=product)
    state.pop("state_id")
    state.pop("log")
    rv = _review.read(review)
    items = {it["id"]: it for it in rv["items"]}
    personal = personal_columns(plan, rv)
    for n in state["graph"]["nodes"]:
        if n["type"] != "table":
            continue
        if n.get("key"):
            res = (items.get(n["key"]["id"], {}).get("check") or {}).get("result")
            if res:
                n["key"]["counted"] = res
            n["key"]["rule_words"] = rule_words(n["key"]["rule"])
        if personal.get(n["name"]):
            n["personal"] = personal[n["name"]]
    for e in state["graph"]["edges"]:
        if e["type"] == "relationship":
            e["rule_words"] = rule_words(e["rule"])
    if app_cards is not None:
        state["dry_runs"] = [app_card(c) for c in app_cards if isinstance(c, dict)]
    state["version"] = 2
    state["built"] = built_items(built)
    state["verify"] = verify_section(verify, state["built"])
    state["drift"] = drift_section(rv, drift, state["graph"]["edges"])
    state["source_plan"] = source_plan_section(source_plan, landing if source_plan else None)
    if requirements_readable:                            # VL4h: the view takes a pasted list for this source
        state["source_plan"]["in_view"] = True
    if preview is not None:                              # VL4f: AP2's dry run in the view, labels never kept
        state["preview_answers"] = (preview if isinstance(preview, dict) and preview.get("status") in ("given", "not_computed")
                                    and "answers" not in preview else preview_section(preview))   # kept already sectioned
    lin = lineage_section(lineage_answer)
    if lin is not None:
        state["lineage"] = lin
    parts = link_parts(state["checks"].get("links") or {}, state["checks"].get("open") or [])
    if parts:                                            # APFIX1: the map's "What was counted" says the Plan stage's words
        state["checks"]["link_parts"] = parts
    state["stages"] = stages({**state, "lineage_readable": lineage_readable, "requirements_readable": requirements_readable})
    state["state_id"] = "state-" + _digest(state)[:16]
    state["log"] = _log(rv, log)
    return state


def plan_of_review(review: dict) -> Plan:
    """The plan a review file stands for, from its snapshot alone (tables, column types, keys and links with their
    rules): what the state needs to draw it without reading the source again. Pure; the review is not changed."""
    from .infer import Relationship
    from .refused_names import leave_out, refused
    from .schema import Column, Schema, Table
    snap = review.get("snapshot") or {}
    s = Schema(schema=str(snap.get("schema") or (review.get("source") or {}).get("schema") or ""))
    keys, keyless = {}, []
    for name, t in (snap.get("tables") or {}).items():
        s.tables[name] = Table(name, [Column(c, ty) for c, ty in (t.get("columns") or {}).items()], schema=s.schema)
        if t.get("key"):
            keys[name] = (list(t["key"]), t.get("key_rule") or "K3")
        else:
            keyless.append(name)
    rels = [Relationship(r["source"], list(r["columns"]), r["target"], list(r["target_columns"]), r.get("rule") or "")
            for r in snap.get("relationships") or []]
    leave_out(s)                                                  # HARDEN1: a name refused in the file goes, with the key and links on it
    if s.left_out:
        keyless += [t for t, (cols, _) in keys.items() if any(map(refused, cols))]
        keys = {t: v for t, v in keys.items() if t in s and t not in keyless}
        keyless = [t for t in keyless if t in s]
        rels = [r for r in rels if r.source in s and r.target in s and not any(map(refused, [*r.source_cols, *r.target_cols]))]
    return Plan(schema=s, keys=keys, relationships=rels, keyless=sorted(keyless))


def empty(product: str | None = None, log: list[dict] | None = None) -> dict:
    """A version 2 state with nothing read yet: every stage "Not started", the Source stage's next step to choose the
    data. What the view shows before the session has a plan."""
    state = {"format": FORMAT, "version": 2, "experimental": True, "read_only": True,
             "product": {"id": product, "plan_id": None, "source": None, "schema_fingerprint": None, "scope": None},
             "graph": {"format": GRAPH_FORMAT, "version": GRAPH_VERSION, "nodes": [], "edges": []},
             "checks": {"keys": None, "links": None, "sentence": None, "open": [], "checked_at": None},
             "decisions": {"open": [], "questions": [], "made": []},
             "measures": {"from": "semantic_model_draft", "suggested": []}, "dry_runs": [],
             "preview_answers": {"status": "not_computed", "items": [],
                                 "note": "Filled by the preview answers (VL3) when they run; empty here."},
             "built": [], "verify": verify_section(None, []), "drift": {"status": "not_read", "changes": {}, "links_failing": []},
             "source_plan": source_plan_section(None)}
    state["stages"] = stages(state)
    state["state_id"] = "state-" + _digest(state)[:16]
    state["log"] = [{k: e[k] for k in ("at", "step", "tool", "what", "result") if k in e} for e in log or []]
    return state
