"""AP2: the writing half of the guided chat at /app (guided_app.py): decide, dry run, create and verify.

The founder's decision stands (24 November 2026): no AI model in the product; guided choices; rules decide, rows prove,
the person approves. Nothing here has rules of its own. Every step is an engine the product already has, called with
the signed-in person's own on-behalf-of tokens (guided_app.SessionTokens, through server.workload_tokens):

- Decide: the `start` tool's decide step (server.start). The page shows each open decision from the check as a card (the
  options, the counts behind each, the rule that proposed it); a tap runs `start` again with the arguments of the
  start answer's own button for that option, so the decision is recorded in the guided path's shared state
  (flow_state.record, tapped) exactly as on the Start Krusgraph card.
- Dry run: the Fabric workload's build (workload_api.build_request and run_build_many): the silver and gold notebooks,
  the pipeline, the semantic model, the report and the data agent, each through its own MCP tool, on the review file
  of the person's decisions (server._review_file with the flow's decisions and accepted links: review_plan's file, the
  check counted). Each item is marked as the workload marks it (decision_of: create, update in place, already built,
  waits for a choice, refused), with its definition and the exact target (workspace › lakehouse). The build workspace
  and lakehouse are chosen as the workload's target (target_request: another workspace than the source's, one of its
  lakehouses or the default the engine names).
- Create: only after the page's confirm dialog, which lists each item by name, sends back the dry run's token and those
  names. The token is the digest of what the dry run showed (the inputs, the plan, each item's name and action, the
  confirm_update of an item updated in place); it is kept in this process for this session only, used once, and
  older than DRY_TTL it is stale. Before anything is written the dry run is made again; if its token differs (a
  decision changed, an item appeared in the workspace, the plan changed), nothing is written and the person sees why.
  Then each item is one background operation (operations.py, as the workload's Prefer: respond-async), run by
  workload_api.run_build_background: one output per request, capacity throttling waited out, Fabric's long-running
  operations followed, an item still in Fabric's hands answered as started (pending_fabric), never failed for it. The
  workload's own rules hold: an item someone else made is never written, a report is never updated, a missing
  permission is said as kind consent; nothing is ever deleted.
- Verify: workload_api.run_verify, verify_build's rules on what this session created (W4/W5: across workspaces when
  the build is in another workspace than the source's), with its next steps. Checked by rules, not by AI.
- AP3 (guided_care.py): "Update the build in place" of a data product the person built is this same dry run, Create and
  verify, on a basis: that product's review as `previous` (review_plan re-plans the source with its decisions carried
  over), the items it built (so they are this build's own and are updated in place) and their names. The basis is
  looked up on the server by the product's id; the page never sends a plan, a review or an item id.

What is kept: per session, in memory, next to the session itself (guided_app.SESSIONS): the last dry run (its token,
inputs and review file) and the items this session created (the workload keeps those in outputs.json; here they let a
second dry run say "already built from this plan"). Never a token in a page or a log line.
"""
from __future__ import annotations

import hashlib
import re
import json
import secrets
import threading
import time

from .guided_app import MAX_SESSIONS, NAME_MAX, Store

DRY_TTL = 900                     # seconds a dry run's token stays fresh
OUTPUTS = (("silver_notebook", "silver"), ("gold_views", "gold"), ("pipeline", "pipeline"), ("semantic_model", "model"),
           ("report", "report"), ("data_agent", "agent"))
# VL4e: the API for GraphQL and the ontology, offered only while KRUSGRAPH_STUDIO_VIEW is on (guided_studio.on), through
# the same dry run, confirm and Create; the workload's build already knows both (create_backend, create_ontology)
OUTPUTS_STUDIO = (("graphql", "api"), ("ontology", "ontology"))
REVIEWS = {"accepted": "Accepted", "rejected": "Rejected", "skipped": "Skipped for now"}
DEFINITION_MAX = 24000            # characters of one item's definition shown under "Show definition"
DEFINITION_KEYS = {"silver_notebook": ("notebook", "steps"), "gold_views": ("notebook", "views"),
                   "pipeline": ("pipeline", "steps"), "semantic_model": ("parts",), "report": ("report",),
                   "data_agent": ("agent",), "graphql": ("summary", "definition"),
                   "ontology": ("summary", "parts")}
BADGE = {"create": "New", "update": "Update in place", "skip": "Already built", "choose": "Waits for your choice",
         "refuse": "Not written", "error": "Not written"}
WRITES = ("create", "update")     # the actions Create carries out; every other card writes nothing
CHECKED_BY = "Checked by rules, not by AI"
STALE = "Something changed since this dry run, so nothing was written."

BUILDS = Store(MAX_SESSIONS)      # per session digest: {"dry": {...}, "run": {...}, "created": [...]}
_LOCK = threading.Lock()


def _state(sid: str) -> dict:
    with _LOCK:
        st = BUILDS.get(sid)
        if st is None:
            st = {"created": []}
            BUILDS.put(sid, st, time.time() + 2 * 3600)
        return st


def outputs(source: str, schema: str, names: dict | None = None, all_kinds: bool = False) -> list[dict]:
    """The items a dry run shows, named as the start path names them (start_flow.base_name): <stem>_silver, ...; AP3:
    an update in place keeps the names the data product's items have (`names`, {kind: name}). BLD1: `all_kinds` (the
    build screen, build_all.py, only while KRUSGRAPH_BUILD_ALL is on) gives the API and the ontology too."""
    from .guided_studio import on as studio_on
    from .start_flow import base_name
    stem = base_name(source, schema)
    kinds = OUTPUTS + (OUTPUTS_STUDIO if studio_on() or all_kinds else ())     # VL4e: two more kinds, only with the view's switch on
    return [{"kind": k, "name": str((names or {}).get(k) or f"{stem}_{suffix}")[:123]} for k, suffix in kinds]


def _ours(st: dict, basis: dict | None, *more: list) -> list[dict]:
    """The items this build may update: this session's, AP3's data product's (basis) and any given; each id once."""
    seen, out = set(), []
    for c in [*(basis or {}).get("created", []), *st["created"], *[x for m in more for x in m]]:
        key = str(c.get("id") or "").lower()
        if key and key not in seen:
            seen.add(key)
            out.append(c)
    return out


def chosen(data: dict) -> dict | None:
    """The workspace, source and schema a build call names, trimmed, or None when one is missing."""
    c = {k: str(data.get(k) or "").strip()[:NAME_MAX] for k in ("workspace", "source", "schema")}
    return c if all(c.values()) else None


def flow(tokens, c: dict) -> dict:
    """The decisions and accepted links of this person's path for (workspace, source, schema): flow_state, as the start
    tool recorded them."""
    from . import flow_state
    return flow_state.state(tokens.who, c["workspace"], c["source"], c["schema"]) or {}


def hold_open(rv: dict) -> dict:
    """SKIP1: the review file the build uses, with every item the person left open ("Skip for now", review "open")
    marked rejected with review.HELD_OPEN, so workload_api.apply_review leaves it out, as the Decide option says ("the
    build leaves the link out until you decide"). A copy: the review file the person downloads and the decisions in
    flow_state keep "open" and "skipped". Items nobody decided ("proposed") and accepted or rejected ones are unchanged."""
    import copy
    from .review import HELD_OPEN
    out = copy.deepcopy(rv)
    for it in out.get("items") or []:
        if isinstance(it, dict) and it.get("review") == "open":
            it["review"], it["reason"] = "rejected", HELD_OPEN
    return out


def built_on(p: dict) -> dict:
    """SKIP1: the review a data product was built on, for its verify and its refresh: held (hold_open) for a product
    built in this /app session, whose Create left the skipped links out; a Krusgraph item's own review.json as it is
    (the item's build does not hold them)."""
    return hold_open(p["review"]) if p.get("origin") == "session" else p["review"]


def review(c: dict, kept: dict, previous: dict | None = None) -> dict:
    """review_plan's file with the person's decisions, the check counted: the start path's own (server._review_file).
    AP3: with `previous` (a data product's review) its decisions, keys and confirmed links carry over to the new plan.
    APDL2: on a plan over several schemas the document links are counted too (read-only; a link is accepted only in the
    Krusgraph item's Decide step, and such a decision comes with `previous`)."""
    from . import server
    return server._review_file(c["workspace"], c["source"], c["schema"], None, kept.get("confirmed"),
                               recorded_decisions(kept), previous, True, None, 60, None, documents=True)


def recorded_decisions(kept: dict) -> list[dict] | None:
    """FIX2: the path's decisions as the review file takes them. "Skip for now" is recorded as review "skipped" (the
    start card's word); the review file has no such review (review.REVIEW), and a skipped decision is still open, so it
    goes in as "open". SKIP1: /app's dry run and Create then leave that link out (hold_open), as the Decide option says;
    the review file the person downloads keeps it open. The flow state itself keeps "skipped"."""
    ds = kept.get("decisions")
    if not ds:
        return ds
    return [{**d, "review": "open"} if isinstance(d, dict) and d.get("review") == "skipped" else d for d in ds]


def _request(c: dict, rv: dict, target: dict | None, update: list[str], confirm: dict, *, dry_run: bool,
             created: list[dict], only: list[str] | None = None, model: str | None = None, names: dict | None = None,
             preview: bool = False, all_kinds: bool = False) -> dict:
    """The workload's build request (workload_api.build_request: its checks, its shape)."""
    from . import server, workload_api as W
    ws_id = server._workspace_id(c["workspace"], server._headers(None))
    outs = outputs(c["source"], c["schema"], names, all_kinds)
    if model:
        outs = [{**o, "model": model} if o["kind"] == "report" else o for o in outs]
    if preview and dry_run:                                 # VL4f: the studio view's preview answers (switch on only)
        outs = [{**o, "preview": True} if o["kind"] == "semantic_model" else o for o in outs]
    body = {"workspace": ws_id, "source": c["source"], "source_name": c["source"], "schema": c["schema"], "review": hold_open(rv),
            "outputs": outs, "dry_run": dry_run, "created": created, "skip_built": not dry_run,
            "update": list(update) or None, "confirm": dict(confirm) or None,
            "target": ({"workspace": target["workspace_id"], "where": "item",
                        **({"lakehouse": target["lakehouse"]} if target.get("lakehouse") else {})} if target else None)}
    if only:
        body["only"] = only
    return W.build_request({k: v for k, v in body.items() if v is not None})


def token_of(c: dict, kept: dict, target: dict | None, update: list[str], rv: dict, out: dict, basis: dict | None = None) -> str:
    """What the dry run showed, as a digest: the inputs, the plan and each item's name, action and update confirmation
    (AP3: and the data product it updates)."""
    cards = [[x.get("output"), x.get("name"), x.get("type"), x.get("would"), (x.get("decision") or {}).get("action"),
              x.get("confirm_update")] for x in out.get("outputs") or []]
    raw = json.dumps([c, *([basis["key"]] if basis else []), kept.get("decisions"), kept.get("confirmed"), target, sorted(update), rv.get("plan_id"),
                      rv.get("schema_fingerprint"), (out.get("build_in") or {}).get("workspace_id"),
                      (out.get("target") or {}).get("lakehouse"), (out.get("lakehouse") or {}).get("name"), cards],
                     sort_keys=True, default=str)
    return "dry-" + hashlib.sha256(raw.encode()).hexdigest()[:32]


def _definition(kind: str, answer: dict) -> str:
    """What Create sends for this item, as text for "Show definition": the semantic model's parts, the pipeline's
    definition, the notebooks' steps, the report's page, the agent's instructions. Shortened past DEFINITION_MAX."""
    if kind == "semantic_model" and isinstance(answer.get("parts"), dict):
        text = "\n\n".join(f"--- {p}\n{t}" for p, t in answer["parts"].items())
    else:
        text = json.dumps({k: answer[k] for k in DEFINITION_KEYS.get(kind, ()) if k in answer}, indent=1, ensure_ascii=False)
    if len(text) > DEFINITION_MAX:
        text = text[:DEFINITION_MAX] + "\n… (shortened here; Create sends the whole definition)"
    return text


def where(out: dict, c: dict) -> dict:
    """The exact target: {workspace, lakehouse, line: "build › build_lh", words}."""
    place = out.get("build_in") or {}
    ws = place.get("name") or c["workspace"]
    t = out.get("target") or {}
    lh_plan = out.get("lakehouse") or {}
    if t.get("lakehouse"):
        lh = t["lakehouse"]
    elif lh_plan.get("name"):
        lh = lh_plan["name"]
    else:
        lh = c["source"]                                    # the source lakehouse writes into itself (its silver, gold schemas)
    words = [x for x in (place.get("words"), lh_plan.get("words"), t.get("words")) if x]
    return {"workspace": ws, "workspace_id": place.get("workspace_id"), "lakehouse": lh, "line": f"{ws} › {lh}",
            "cross": bool(place.get("cross")), "words": words}


def card(x: dict, workspace_id: str | None = None) -> dict:
    """One item as the page draws it, the same for the dry run and Create."""
    from .mcp_apps_build import item_url
    d = x.get("decision") or {}
    a = x.get("answer") or {}
    action = d.get("action") or ("refuse" if x.get("refusal") else "error" if a.get("error") else "create")
    out = {"kind": x.get("output"), "label": x.get("label"), "name": x.get("name"), "type": x.get("type"),
           "action": action, "badge": BADGE.get(action, ""), "words": d.get("words") or ""}
    if x.get("dry_run") and action == "create" and not a.get("error"):
        out["words"] = ""                                   # APPOL3: the badge "New" says it; not "Create will create it." per item
    if x.get("dry_run") and not a.get("error") and action in WRITES:
        out["definition"] = _definition(str(x.get("output")), a)
    if x.get("consent") or (a.get("kind") == "consent") or (x.get("refusal") or {}).get("kind") == "consent":
        con = x.get("consent") or x.get("refusal") or a
        out["consent"] = {k: con[k] for k in ("error", "hint", "scope") if con.get(k)}
        if con.get("entra_steps"):
            out["consent"]["steps"] = [str(s) for s in con["entra_steps"]][:6]
    if x.get("created"):
        out["created"] = [{"type": i.get("type"), "name": i.get("name"),
                           "url": item_url(i.get("workspace") or workspace_id or "", i.get("type") or "", i.get("id") or "")}
                          for i in x["created"]]
    if x.get("portal_steps"):
        out["steps"] = [str(s) for s in x["portal_steps"]][:6]
    if x.get("pending_fabric") or a.get("kind") in ("pending_fabric", "timeout"):
        out["action"], out["badge"] = "started", "Started"
        out["words"] = " ".join(v for v in (a.get("error"), a.get("hint")) if v) or (
            "Sent once; Fabric is still working on it. A new dry run shows it as built when Fabric has finished.")
    if x.get("waiting_capacity"):
        out["action"], out["badge"] = "capacity", "Capacity busy"
        out["words"] = "Fabric is still throttling the capacity; nothing more was sent. Try Create again later."
    return out


def dry_run(tokens, sid: str, c: dict, target: dict | None, update: list[str], basis: dict | None = None,
            all_kinds: bool = False) -> dict:
    """The dry run, kept for this session with its token. Writes nothing. AP3: `basis` (guided_care.basis) makes it the
    update in place of a data product the person built. BLD1: `all_kinds` is the build screen (build_all.py): every
    item kind, open decisions left out of the plan (build_all.hold_open), and the ticked items as the ones Create
    writes; the token and the confirm are this function's own."""
    from . import server, workload_api as W
    from .start_flow import _decided_line
    st = _state(sid)
    with server.workload_tokens(tokens):
        kept = flow(tokens, c)
        rv = _review_for(c, kept, basis, all_kinds)
        from .guided_studio import on as studio_on
        texts: dict = {}
        keep = server.NOTEBOOK_TEXTS.set(texts if basis else None)    # LC1: the notebook texts the dry run builds
        try:
            out = W.run_build_many(_request(c, rv, target, update, {}, dry_run=True, created=_ours(st, basis),
                                            names=(basis or {}).get("names"), preview=studio_on(), all_kinds=all_kinds))
        finally:
            server.NOTEBOOK_TEXTS.reset(keep)
        changed = notebook_changes(out, basis, texts) if basis and not out.get("error") else {}
        # LC2: the code the update sends per notebook, kept with the dry run: the approval's version "after"
        from .lifecycle import sent_texts
        sent = sent_texts(out.get("outputs") or [], texts) if basis and basis.get("code_rules") and not out.get("error") else {}
    if out.get("error"):
        return {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)}
    token = token_of(c, kept, target, update, rv, out, basis)
    place = where(out, c)
    cards = [card(x) for x in out.get("outputs") or []]
    if basis:
        care_words(cards, basis)
        for x in cards:                                     # LC1: each notebook's change against the one in Fabric now
            if changed.get(x.get("kind")):
                x["change"] = changed[x["kind"]]
    confirm = {x["output"]: x["confirm_update"] for x in out.get("outputs") or [] if x.get("confirm_update")}
    st["dry"] = {"token": token, "at": time.time(), "c": c, "target": target, "update": list(update), "rv": rv,
                 "confirm": confirm, "basis": basis, "sent": sent, "items": [{"kind": x["kind"], "name": x["name"], "label": x["label"]}
                                               for x in cards if x["action"] in WRITES]}
    screen = None
    if all_kinds:                                           # BLD1: the ticked items are the ones Create writes
        from . import build_all
        screen = build_all.screen(out, cards, rv)
        st["dry"].update(all=True, writable=list(st["dry"]["items"]), build_all=screen)
        st["dry"]["items"] = build_all.ticked_items(st["dry"]["items"], screen)
    st.pop("run", None)
    from .guided_studio import remember_dry
    remember_dry(sid, cards, next((((x.get("answer") or {}).get("preview_answers")) for x in out.get("outputs") or []
                                   if x.get("output") == "semantic_model"), None))   # VL4b/VL4f: only while the view is on
    from .guided_app import log
    log("dry_run", items=len(cards), writes=len(st["dry"]["items"]), cross=place["cross"])
    v = {"stage": "dry_run", "who": "builder", "token": token, "target": place, "items": cards,
         "creates": st["dry"]["items"], "note": W.NOTHING_CHANGED, "chosen": c,
         # SKIP1: a skipped link is left out of this dry run and its Create (hold_open), so the line says so ("the
         # next steps leave it out until you decide"), not the start tool's "kept open, decide it before you build"
         "decided": [_decided_line(d) for d in kept.get("decisions") or [] if isinstance(d, dict)]}
    from . import document_links as DL                     # APDL2: the document links the plan holds, one line, read-only
    built = [str(x) for x in (out.get("document_links") or {}).get("builds") or []]
    docs = DL.dry_run_view(rv.get("document_links"), built[0].split(".", 1)[0] if built else "gold")
    if docs:
        v["document_links"] = docs
    if out.get("left_out_by_review"):
        v["left_out"] = [str(x.get("what") or x.get("id")) if isinstance(x, dict) else str(x) for x in out["left_out_by_review"]][:20]
    if out.get("access"):
        v["access"] = str(out["access"]).removesuffix(" Nothing is written.")     # APPOL4 (3): the head says it
    if basis and basis.get("code"):
        from . import care_code
        v["care"] = {"title": "What this update mends, by rules", "lines": [f"{i['rule']}: {i['what']}" for i in basis["code"]
                                                                              if i.get("fix") == "update"][:6],
                     "after": care_code.AFTER, "record": RECORD}
        if basis.get("rejected"):                           # LC2: the update rebuilds from the source now
            v["care"]["also"] = ("It rebuilds the notebooks from the source now, so it also brings in what you rejected: "
                                 + "; ".join(basis["rejected"]) + ".")
    if (out.get("keep_fresh") or {}).get("applies"):              # OPS1: the same block as the workload's /build
        v["keep_fresh"] = keep_fresh_view(out["keep_fresh"])
    waiting = [x["name"] for x in cards if x["action"] == "choose"]
    n = len(st["dry"]["items"])
    # APFIX2: where it builds is said once, on the line under this one ("Builds in: workspace › lakehouse");
    # APPOL4 (3): that nothing is written yet is said by the head
    v["say"] = (f"The dry run: {n} item{'' if n == 1 else 's'} would be written."
                if n else "The dry run: nothing would be written.")
    if waiting:
        v["say"] += f" {len(waiting)} wait{'s' if len(waiting) == 1 else ''} for your choice: update in place or a new name."
    if screen is not None:
        v["build_all"] = screen
    return v


def _review_for(c: dict, kept: dict, basis: dict | None, all_kinds: bool) -> dict:
    """The review file a dry run and its confirm build on; BLD1: on the build screen, with every open decision left out
    (build_all.hold_open), never accepted."""
    rv = review(c, kept, (basis or {}).get("previous"))
    if all_kinds:
        from .build_all import hold_open
        rv = hold_open(rv)
    return rv


def notebook_changes(out: dict, basis: dict, texts: dict | None = None) -> dict:
    """LC1: for an update in place of a data product (guided_care.basis), each notebook the dry run would rewrite against
    the notebook of that name in the build's workspace now (care_code.changes). Reads only: the workspace's item list
    once and each notebook's definition; a notebook not read is said on its own line."""
    from . import care_code, server
    headers = server._headers(None)
    ws = (out.get("build_in") or {}).get("workspace_id") or next(
        (str(c.get("workspace")) for c in basis.get("created") or [] if c.get("type") == "Notebook" and c.get("workspace")), "")
    listing: list = []
    if ws:
        try:
            listing = [i for i in server._workspace_items(ws, headers) if i.get("type") == "Notebook"]
        except Exception:                                   # noqa: BLE001 — then each notebook says it was not read
            listing = None

    def read_now(name: str):
        if listing is None or not ws:
            raise RuntimeError("the build workspace's item list could not be read")
        hit = next((i for i in listing if str(i.get("displayName") or "").lower() == name.lower()), None)
        if hit is None:
            return None
        return server._item_definition_parts(ws, "notebooks", hit["id"], headers).get("notebook-content.py") or ""
    return care_code.changes(out.get("outputs") or [], read_now, texts)


RECORD = ("Create also records your approval and the notebooks' code before and after the update in the Lifecycle "
          "record, in the Files of the lakehouse with the health table (for this session only if it cannot be written there).")
UNCHANGED = "Unchanged: verify_build read it back as the dry run, so Create leaves it as it is."
WITH_PIPELINE = ("Written with the pipeline below: the pipeline's update writes its silver, gold and check notebooks, so "
                 "this one is not written on its own.")


def care_words(cards: list[dict], basis: dict) -> None:
    """AP3b: an update in place of a data product (guided_care.basis) says the same as the report that proposed it. The
    items the report's verify_build found different are the ones updated (basis update, guided_care.verdicts); an item
    it read back as the dry run is "Unchanged"; a notebook the pipeline's update writes says so. Only the words and the
    badge change: what Create writes is the dry run's decision, as before."""
    v = (basis.get("verdicts") or {})
    outs, items = v.get("outputs") or {}, v.get("items") or {}
    upd = set(basis.get("update") or [])
    for x in cards:
        info = outs.get(x.get("kind")) or {}
        if x["action"] == "update" and info.get("differs"):
            x["words"] = (f"Create will update it in place: verify_build found {', '.join(info['differs'])} different from the "
                          "dry run" + (", built by an earlier version of Krusgraph" if info.get("earlier") else "") + ".")
        elif x["action"] == "skip":
            if x.get("kind") in ("silver_notebook", "gold_views") and "pipeline" in upd:
                x["badge"], x["words"] = "With the pipeline", WITH_PIPELINE
            elif items.get(str(x.get("name") or "").lower()) == "same" or (info.get("state") == "same" and not info.get("differs")):
                x["badge"], x["words"] = "Unchanged", UNCHANGED


def places(tokens) -> dict:
    """The workspaces this person can build in (server._workspaces), for "Change where to build"."""
    from . import server
    with server.workload_tokens(tokens):
        listed = server._workspaces(server._headers(None))
    return {"workspaces": [{"id": str(w.get("id")), "name": str(w.get("name") or w.get("displayName") or w.get("id"))}
                           for w in listed if w.get("id")][:200]}


def lakehouses(tokens, workspace_id: str) -> dict:
    """The lakehouses of one workspace this person can see, for the build's lakehouse."""
    from . import server
    with server.workload_tokens(tokens):
        ids = {str(w.get("id")).lower(): w for w in server._workspaces(server._headers(None)) if w.get("id")}
        w = ids.get(str(workspace_id).lower())
        if w is None:
            return {"error": "That workspace is not one you can open.", "kind": "not_found"}
        items = server._list_items(str(w["id"]), server._headers(None))
    names = sorted({str(i.get("displayName")) for i in items if i.get("type") == "Lakehouse" and i.get("displayName")},
                   key=str.lower)
    return {"workspace": {"id": str(w["id"]), "name": str(w.get("name") or w.get("displayName") or w["id"])},
            "lakehouses": names[:200]}


def target_of(tokens, c: dict, data) -> dict | None:
    """The build target the page asked for, checked: a workspace this person can see (by id) other than the source's,
    and a lakehouse of it by name (or none: the engine's default). None: build in the source's workspace."""
    from . import server
    if not isinstance(data, dict) or not data.get("workspace"):
        return None
    want = str(data["workspace"]).strip().lower()
    with server.workload_tokens(tokens):
        headers = server._headers(None)
        source_ws = str(server._workspace_id(c["workspace"], headers)).lower()
        listed = {str(w.get("id")).lower(): w for w in server._workspaces(headers) if w.get("id")}
    if want == source_ws:
        return None
    if want not in listed:
        raise ValueError("That workspace is not one you can open.")
    lh = str(data.get("lakehouse") or "").strip()[:NAME_MAX]
    if lh:
        names = lakehouses(tokens, want).get("lakehouses") or []
        if lh not in names:
            raise ValueError("That lakehouse is not in the workspace you chose.")
    return {"workspace_id": str(listed[want]["id"]), **({"lakehouse": lh} if lh else {})}


def confirm(tokens, sid: str, token: str, names: list[str], reason: str = "", actor: dict | None = None,
            gate=None) -> dict:
    """Create's gate: the dry run's token, fresh and unused, and exactly the names it showed; then the dry run once more
    with the same inputs, whose token must be the same. On any difference nothing is written. LC2: an update in place for
    code proposals is their approval: with the person's reason it goes to the Lifecycle record (guided_care.note_approved)
    before the first item is written. SEC3: `gate` (/app's billing gate) is called once all of that has passed, before
    the run is recorded; when it raises, the dry run's token stays good, so the person can confirm again later."""
    from . import server, workload_api as W
    st = _state(sid)
    dry = st.get("dry")
    if not dry or not isinstance(token, str) or token != dry["token"]:
        return {"error": STALE, "kind": "stale", "hint": "Run the dry run again: Create writes only what the latest dry run showed."}
    if time.time() - dry["at"] > DRY_TTL:
        st.pop("dry", None)
        return {"error": STALE, "kind": "stale", "hint": f"A dry run is fresh for {DRY_TTL // 60} minutes. Run it again."}
    want = sorted(x["name"] for x in dry["items"])
    if not isinstance(names, list) or sorted(str(n) for n in names) != want or not want:
        return {"error": "The names you confirmed are not the ones the dry run would write; nothing was written.",
                "kind": "bad_request", "hint": "Confirm the list the dry run shows."}
    st.pop("dry", None)                                      # one Create per dry run: the token is used now
    c, target, update, basis = dry["c"], dry["target"], dry["update"], dry.get("basis")
    every = bool(dry.get("all"))                             # BLD1: the build screen's dry run, made the same way again
    with server.workload_tokens(tokens):
        kept = flow(tokens, c)
        rv = _review_for(c, kept, basis, every)
        again = W.run_build_many(_request(c, rv, target, update, {}, dry_run=True, created=_ours(st, basis),
                                          names=(basis or {}).get("names"), all_kinds=every))
    if again.get("error") or token_of(c, kept, target, update, rv, again, basis) != token:
        from .guided_app import log
        log("create_refused", reason="stale")
        return {"error": STALE, "kind": "stale",
                "hint": "A decision, the plan or the items in the workspace changed. Run the dry run again and read it."}
    if gate is not None:
        try:
            gate()
        except BaseException:
            st["dry"] = dry                                  # refused before anything was written: the token stays
            raise
    run = {"id": secrets.token_urlsafe(16), "c": c, "target": target, "update": update, "rv": rv,
           "confirm": {x["output"]: x["confirm_update"] for x in again.get("outputs") or [] if x.get("confirm_update")},
           "todo": [x["kind"] for x in dry["items"]], "started": {}, "done": {}, "created": [], "basis": basis,
           "workspace_id": (again.get("build_in") or {}).get("workspace_id")}
    if every:                                               # BLD1: what the receipt names (build_all.receipt)
        run.update(all=True, token=token, build_all=dry.get("build_all"))
    st["run"] = run
    record = None
    if basis and basis.get("code_rules"):                   # LC1: the next report reads whether a run since then held
        from .guided_care import note_approved, note_written
        note_written(sid, basis)
        record = note_approved(tokens, sid, basis, again, dry.get("sent"), reason, actor)    # LC2
    from .guided_app import log
    log("create_confirmed", items=len(run["todo"]))
    return {"run": run["id"], "items": dry["items"], **({"lifecycle": record} if record else {})}


def create_item(tokens, sid: str, run_id: str, kind: str, owner: str, gate=None) -> dict:
    """One confirmed item, in the order the dry run showed, as a background operation (operations.start). Never an item
    the dry run did not show, never one twice. SEC3: `gate` (/app's billing gate) is called once the run and the item
    are the confirmed ones, before the item is started; when it raises, the item can be started again later."""
    from . import operations, server, workload_api as W
    st = _state(sid)
    run = st.get("run")
    if not run or not isinstance(run_id, str) or run_id != run["id"]:
        return {"error": "This Create is not the one confirmed; nothing was written.", "kind": "stale",
                "hint": "Run the dry run again and confirm the names."}
    with _LOCK:                                             # REV: two requests at once never both start the same item
        nxt = next((k for k in run["todo"] if k not in run["started"]), None)
        if kind == nxt:
            run["started"][kind] = time.time()
    if kind != nxt:
        return {"error": "Not the next item of the confirmed list; nothing was written.", "kind": "bad_request",
                "hint": "Create writes the items in the order the dry run showed, each once."}
    if gate is not None:
        try:
            gate()
        except BaseException:
            with _LOCK:
                run["started"].pop(kind, None)
            raise
    model = None
    basis = run.get("basis")
    names = (basis or {}).get("names")
    if kind == "report":                                    # the report binds to the model this Create made (its id), else
        name = next(o["name"] for o in outputs(run["c"]["source"], run["c"]["schema"], names, bool(run.get("all")))
                    if o["kind"] == "semantic_model")
        model = next((i["id"] for i in list(run["created"]) + _ours(st, basis)           # the one built before, by name
                      if i.get("type") == "SemanticModel" and i.get("name") == name), None) or name
    with server.workload_tokens(tokens):
        req = _request(run["c"], run["rv"], run["target"], [k for k in run["update"] if k == kind],
                       {k: v for k, v in run["confirm"].items() if k == kind}, dry_run=False,
                       created=_ours(st, basis, run["created"]), only=[kind], model=model, names=names,
                       all_kinds=bool(run.get("all")))

    def work():
        with server.workload_tokens(tokens):
            try:
                out = W.run_build_background(req)
            except Exception as exc:                        # noqa: BLE001 — explained, never leaked
                from .errors import explain
                out = explain(exc, f"creating {kind}")
        made = [i for i in out.get("created") or [] if isinstance(i, dict) and i.get("id")]
        with _LOCK:
            run["created"] += made
            st["created"] += made
            run["done"][kind] = True
        return out, 200
    op = operations.start("app-create", owner, work, tokens=tokens, output=kind, create=run["id"])
    from .guided_app import log
    log("create_item", output=kind)
    return {"operation_id": op["id"], "kind": kind}


def item_state(tokens, sid: str, op_id: str, owner: str) -> dict:
    """The state of one item's operation; once done, its card (with links to the items in Fabric)."""
    from . import operations
    got = operations.state(op_id, owner, tokens) if isinstance(op_id, str) and len(op_id) <= 64 else None
    if got is None:
        return {"error": "No such step for this sign-in.", "kind": "not_found"}
    out = {"status": got.get("status"), "kind": got.get("output")}
    prog = got.get("progress") or {}
    if prog.get("words"):
        out["words"] = str(prog["words"])[:300]
    if got.get("status") == "lost":
        out["words"] = str(got.get("lost") or "The engine stopped working on this step.")
    if got.get("status") == "done":
        ans = got.get("answer") or {}
        run = _state(sid).get("run") or {}
        if ans.get("error") and not ans.get("outputs"):
            out["item"] = {"kind": got.get("output"), "action": "error", "badge": BADGE["error"],
                           "words": " ".join(str(ans[k]) for k in ("error", "hint") if ans.get(k))[:600]}
        else:
            x = (ans.get("outputs") or [{}])[0]
            out["item"] = card(x, run.get("workspace_id"))
            if ans.get("capacity"):
                out["item"].update(action="capacity", badge="Capacity busy", words=str(ans["capacity"].get("words") or ""))
    return out


from .plain_states import TILES_SENTENCE          # WORD2: the sentence in either wording ("verified", "match the dry run")


def summary_not_on_tiles(summary: str, counts: dict) -> str:
    """APPOL4 (3): the verify card draws its counts as four tiles (items read back, match the dry run, differ, not
    checked); verify_build's sentence that says the same four counts right above them is left out of the card. It is
    dropped only when it says exactly the tiles' counts (a sentence that also counts items "built by an earlier version"
    stays); what follows it ("Figures: ...") stays, and verify_build's own answer is unchanged."""
    m = TILES_SENTENCE.match(summary)
    tiles = tuple(counts.get(k) for k in ("items", "verified", "differs", "not_checked"))
    if not m or tuple(int(x) for x in m.groups()) != tiles:
        return summary
    return summary[m.end():]


def verify(tokens, sid: str) -> dict:
    """verify_build's rules on what this session created (workload_api.run_verify), read-only."""
    from . import server, workload_api as W
    st = _state(sid)
    run = st.get("run")
    if not run or not st["created"]:
        return {"error": "Nothing was created here yet, so there is nothing to verify.", "kind": "not_found"}
    c = run["c"]
    made = _ours(st, run.get("basis"))                      # AP3: an update in place verifies the whole data product
    with server.workload_tokens(tokens):
        ws_id = server._workspace_id(c["workspace"], server._headers(None))
        req = W.verify_request({"workspace": ws_id, "source": c["source"], "source_name": c["source"], "schema": c["schema"],
                                "review": hold_open(run["rv"]), "created": made})   # SKIP1: what Create built on
        out = W.run_verify(req)
    from .guided_studio import remember_verify
    remember_verify(sid, out)                               # VL4b: only while KRUSGRAPH_STUDIO_VIEW is on
    if run.get("all"):                                      # BLD1: the receipt reads verify_build's own answer
        run["verified"] = out
    if out.get("error"):
        return {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)}
    lines = verify_lines(out)
    v = {"stage": "verify", "who": "thinker", "title": CHECKED_BY, "label": str(out.get("label") or ""),
         "summary": summary_not_on_tiles(str(out.get("summary") or ""), out.get("counts") or {}), "counts": out.get("counts") or {}, "lines": lines,
         "next_steps": [{"label": s.get("label"), "why": step_words(s)} for s in out.get("next_steps") or []][:8],
         "note": read_back_note(out.get("note"))}
    if any(isinstance(f, dict) and f.get("action") == "refresh_model" for f in out.get("fixes") or []):
        # AP3b (the founder, 25 November 2026): the proposed refresh as a button that only refreshes: the caretaker's
        # preview, confirm dialog and single-use token (guided_care.refresh_offer); the definition is not written
        from .guided_care import refresh_offer
        got = refresh_offer(sid)
        if got:
            v["refresh"] = got
    if (out.get("keep_fresh") or {}).get("applies"):              # OPS1: the same block as the workload's /verify
        v["keep_fresh"] = keep_fresh_view(out["keep_fresh"])
    from .foundry_step import from_run
    foundry = from_run(run, made)                           # FD1: only when a data agent, model or ontology was built
    if foundry:
        v["foundry"] = foundry
    return v


def keep_fresh_view(block: dict) -> dict:
    """OPS1: keep_fresh.propose's block as /app's card draws it: the title, the sentences, the permissions missing."""
    from . import keep_fresh as KF
    return {"title": block.get("title") or "Keep it running and fresh", "lines": KF.lines(block, 8),
            "schedule": (block.get("schedule") or {}).get("argument"),
            "consent": [{"scope": n["scope"], "step": n["step"]} for n in block.get("consent") or []]}


KEEP_FRESH_FIELDS = ("op", "schedule_id", "schedule", "dry_run", "confirm")


def keep_fresh(tokens, sid: str, data: dict, gate=None) -> dict:
    """OPS1: /app's keep_fresh action {op, schedule_id?, schedule?, dry_run?, confirm?} on the items this session created:
    the workload's own function (workload_api.run_keep_fresh), so /app and the editor answer alike. Nothing is written
    without dry_run=false and the confirm code its dry run gave; a schedule Krusgraph did not make is never changed.
    `gate` (/app's billing gate, as for Create) is called only once the code matches the dry run made again here, just
    before the write, so a confirm that fails its own checks starts no trial."""
    from . import server, workload_api as W
    st = _state(sid)
    run = st.get("run") or {}
    made = _ours(st, run.get("basis"))
    if not made:
        return {"error": "Nothing was created here yet, so there is nothing to keep running.", "kind": "not_found"}
    with server.workload_tokens(tokens):
        ws_id = next((c.get("workspace") for c in made if c.get("workspace")), None) or \
            server._workspace_id((run.get("c") or {}).get("workspace") or "", server._headers(None))
        try:
            req = W.keep_fresh_request({**{k: data[k] for k in KEEP_FRESH_FIELDS if k in data}, "workspace": ws_id,
                                        "created": [c for c in made if c.get("id") and c.get("type")]})
        except W.BadRequest as e:
            return {"error": str(e), "kind": "bad_request"}
        if gate is not None and not req["dry_run"]:
            again = W.run_keep_fresh({**req, "dry_run": True})
            if again.get("confirm") != req["confirm"]:
                return again if again.get("error") else {**again, "kind": "confirm", "error": "The confirm code does not match "
                                                         "this dry run, so nothing was written.", "dry_run": True}
            gate()
        return W.run_keep_fresh(req)


REVIEW_FILE_MAX = 2_000_000       # APFEAT2: characters of one review file the page offers to save (else review_plan's split)
REVIEW_FILE_NOTE = ("Nothing was created or changed in Fabric. Keep the file in your own repository; review_plan takes it "
                    "back as its previous file, so the same decisions apply again.")


def review_file(tokens, c: dict) -> dict:
    """APFEAT2: review_plan's file for the page to save, with the decisions this path recorded and the checks counted:
    the same file the dry run builds on (review(), server._review_file), made with the person's own sign-in. Reads
    only; nothing is kept. A file too large for one answer is review_plan's own split: no file, the groups and why."""
    import json as _json
    from . import review as R, server
    with server.workload_tokens(tokens):
        kept = flow(tokens, c)
        rv = review(c, kept)
    out = _json.loads(R.answer(rv, REVIEW_FILE_MAX))
    from .guided_app import log
    log("review_file", tables=len((rv.get("snapshot") or {}).get("tables") or {}), split=out.get("file_name") is None)
    if out.get("file_name") is None:
        return {"stage": "review_file", "who": "thinker", "file_name": None, "summary": str(out.get("summary") or ""),
                "note": str(out.get("note") or ""), "chosen": c}
    return {"stage": "review_file", "who": "thinker", "chosen": c, "summary": str(out.get("summary") or ""),
            "attention": [str(x) for x in out.get("attention") or []][:6],
            "file_name": out["file_name"], "file": _json.dumps(out["review"], indent=1, ensure_ascii=False) + "\n",
            "report_file_name": out.get("report_file_name"), "report": out.get("report"),
            "decided": len([d for d in kept.get("decisions") or [] if isinstance(d, dict)]), "note": REVIEW_FILE_NOTE}


READ_BACK = "Reading it back changed nothing in Fabric."

# APPOL2: verify_build's state fixes and the after-create steps are written for the MCP tools and the workload editor
# ("Run; or create_pipeline with run_once=true", "Honest: I make an empty App item ..."); the tools keep that wording,
# /app's verify card says the step in plain words. Keyed by the step (a fix's action, or after_create's step).
STEP_WORDS = {
    "run_pipeline": "In Fabric, open the pipeline and choose Run.",
    "app": "An empty App item and a package with one command; the App opens inside Fabric only.",
}


def step_words(step: dict) -> str:
    """A next step's why as /app's verify card says it (STEP_WORDS), else the tool's own words."""
    return STEP_WORDS.get(step.get("step")) or str(step.get("why") or "")


def read_back_note(note) -> str:
    """APPOL1: verify_build's note opens with "Nothing was created or changed in Fabric." (workload_api.NOTHING_CHANGED),
    which is right for the tool but reads as wrong on /app, where the card comes straight after Create: there it says
    that reading back changed nothing; the rest of the note is the tool's own."""
    from .workload_api import NOTHING_CHANGED
    note = str(note or "")
    return READ_BACK + note[len(NOTHING_CHANGED):] if note.startswith(NOTHING_CHANGED) else note


def verify_lines(out: dict) -> list[dict]:
    """verify_build's lines as the page draws them (AP2's card and AP3's report): item, kind, state, said, figures."""
    lines = []
    for x in out.get("lines") or []:
        if not isinstance(x, dict):
            continue
        said = [str(f.get("said")) for f in x.get("figures") or [] if isinstance(f, dict) and f.get("said")][:4]
        lines.append({"item": x.get("item"), "kind": x.get("kind"), "state": x.get("state") or x.get("verdict") or "",
                      "said": str(x.get("said") or x.get("summary") or ""), "figures": said})
    return lines


# ------------------------------------------------------------------ Decide: the start tool's own buttons ------------

def option_words(review_: str, link: dict | None, source_target: tuple[str, str]) -> str:
    """The count behind one option, from the check's own counts on the map (rows with a value, rows that point at
    nothing), in plain words."""
    src, tgt = source_target
    n = int((link or {}).get("rows_with_value") or 0)
    o = int((link or {}).get("orphans") or 0)
    if review_ == "accepted":
        if n and o:
            return f"Keeps the link: {n - o} of {n} rows join; {o} {'goes' if o == 1 else 'go'} to quarantine with the reason."
        return f"Keeps the link: {n} of {n} rows join." if n else "Keeps the link."
    if review_ == "rejected":
        return f"Leaves the link out: nothing built joins {src} to {tgt}."
    return "Leaves it open: the build leaves the link out until you decide."


def decisions_view(out: dict) -> list[dict]:
    """Each decision of the start tool's decide step as a card: the question, the rule that proposed it in words, the
    evidence, the options with the count behind each, and the person's choice when made ("Decided by you")."""
    from .start_flow import RULE_WORDS
    found = (out.get("found") or {}).get("decisions") or []
    links = {}
    for r in ((out.get("map") or {}).get("relationships") or []):
        if isinstance(r, dict) and r.get("id"):
            links["rel:" + str(r["id"])] = r
    acts = [a for a in out.get("actions") or [] if isinstance(a, dict) and a.get("kind") == "decide"]
    cards = []
    for d in found:
        if not isinstance(d, dict) or not d.get("item"):
            continue
        item = str(d["item"])
        link = links.get(item)
        st = (link or {}).get("source") or item.split(":", 1)[-1].split(".")[0]
        tg = (link or {}).get("target") or item.rsplit(">", 1)[-1]
        rule = str(d.get("rule") or "")
        state = str(d.get("state") or "open")
        labels = {a.get("decision"): a.get("label") for a in acts if a.get("item") == item}
        options = []
        for rv in ("accepted", "rejected", "skipped"):
            label = labels.get(rv)
            if not label and state != rv:
                continue
            if not label:                                   # the one taken: start offers only the others
                label = {"accepted": "Accept with quarantine" if d.get("check") == "failed" else "Accept",
                         "rejected": "Reject", "skipped": "Skip for now"}[rv]
            options.append({"review": rv, "label": str(label).replace("Change to ", ""), "words": option_words(rv, link, (st, tg)),
                            **({"selected": True} if state == rv else {})})
        cards.append({"item": item, "what": item.split(":", 1)[-1].replace(">", " \u2192 "), "question": str(d.get("question") or ""), "evidence": [str(x) for x in d.get("evidence") or []][:6],
                      "count": str(d.get("count") or ""), "rule": rule,
                      "rule_words": RULE_WORDS.get(rule) or ("Krusgraph's list of known SAP keys and links (the SAP pack)"
                                                              if rule == "SAP pack" else ""),
                      "check": str(d.get("check") or ""), "state": state,
                      **({"decided": f"Decided by you: {REVIEWS.get(state, state)}"} if state != "open" else {}),
                      "options": options})
    return cards


def remember_rules(sid: str, cards: list[dict]) -> list[dict]:
    """An accepted link is passed on as confirmed, so the review names its rule "confirmed" from then on. The rule that
    proposed it, as this session saw it while the decision was open, stays on its card."""
    seen = _state(sid).setdefault("rules", {})
    for x in cards:
        if x.get("rule") and x["rule"] != "confirmed":
            seen[x["item"]] = (x["rule"], x.get("rule_words") or "")
        elif x.get("rule") == "confirmed":
            rule, words = seen.get(x["item"]) or ("", "")
            x["rule"], x["rule_words"] = (rule, words) if rule else ("confirmed", "a link you confirmed")
    return cards


def decide_action(out: dict, item: str, review_: str) -> dict | None:
    """The arguments of the start answer's own button for (item, review): what the Start Krusgraph card would send."""
    for a in out.get("actions") or []:
        if (isinstance(a, dict) and a.get("kind") == "decide" and a.get("item") == item and a.get("decision") == review_
                and isinstance(a.get("arguments"), dict)):
            return a["arguments"]
    return None
