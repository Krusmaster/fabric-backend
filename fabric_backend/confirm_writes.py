"""2026-12-26, round CONFIRM1: a creating tool asks for a yes before dry_run=false changes Fabric. Behind the operator
switch KRUSGRAPH_CONFIRM_WRITES (off by default; off, the tools, the listing and the answers are as before).

Why. A creating tool answers with a dry run by default and changes Fabric only with dry_run=false. Nothing ties that
second call to a dry run the user has seen: a model can call dry_run=false straight away. With the switch on, the
user sees what will be created (item names, workspace and counts, taken from the dry run) before anything changes.

Two ways to get the yes, chosen per call:

- The client declared form elicitation (ClientCapabilities.elicitation; a bare `elicitation: {}` counts as form, as in
  the MCP specification and the python-sdk). The server asks with a short form through the SDK's Resolve/Elicit
  (mcp.server.mcpserver.resolve), which speaks both protocol forms: a standalone elicitation/create request up to
  2025-11-25, and an InputRequiredResult round from 2026-07-28 on (the form a stateless server can use). Only an
  accept with confirm=true goes on; decline, cancel or confirm=false answers kind `not_confirmed` (no error) and
  nothing is written.
- Any other client. The dry run's answer carries `confirm_token`: an HMAC-SHA256 over the tool's name, its arguments
  (normalised: defaults filled in, keys sorted, dry_run, check and the token left out) and a hash of the dry run's plan
  (what the write would send: the API definition, or the views' SQL), with an expiry (TOKEN_SECONDS). dry_run=false
  then needs that token. Missing, expired or not matching (other arguments, another tool, or a plan that changed since
  the dry run) answers kind `confirm_needed` (no error) with what would be created and a hint; nothing is written.

The key is KRUSGRAPH_CONFIRM_KEY when set (a secret, an app setting; never in the repository). Without it each process
draws a random key at its first use: a token then holds only in that process, so it does not survive a restart and
is refused by another replica (the answer is confirm_needed, and a new dry run gives a token that works). The token
and the key are never logged here, and the answers name neither the key nor anything derived from it but the token.

A tool opts in through OPT_IN (its name -> the function that reads the dry run's facts and plan). CONFIRM1 opted in
create_backend and create_views; round FOLLOW1 (2026-12-26) the other creating tools: create_semantic_model,
create_report, create_ontology, create_data_agent, create_silver_notebook, create_gold_views, create_pipeline,
create_drift_monitor and publish_catalog. What a dry run leaves out to fit one answer (a semantic model's or an
ontology's table parts, a pipeline's notebooks) the tool hands to `unshown` during the dry run, so the plan hash covers
what the write would send and not only what the answer shows. `unshown` does nothing outside this module's dry run.
"""
from __future__ import annotations

import base64
import contextvars
import hashlib
import hmac
import inspect
import json
import os
import re
import secrets
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, Field

from .codegen import one_line

SWITCH = "KRUSGRAPH_CONFIRM_WRITES"
KEY_ENV = "KRUSGRAPH_CONFIRM_KEY"
TOKEN_SECONDS = 15 * 60
TOKEN_PREFIX = "kgc1"
NOT_CONFIRMED = "not_confirmed"
CONFIRM_NEEDED = "confirm_needed"
MAX_NAMES = 12                 # names listed in the form; more are counted
_ON = {"1", "true", "yes", "on"}
_SKIP_ARGS = {"dry_run", "check", "ctx", "confirm_token", "confirmation"}
# FOLLOW1: a tool's own confirm code of its dry run (publish_catalog's confirm over its writes, create_pipeline's
# confirm_jobs over what runs). It is empty in the dry run and set in the write, so it is not one of "the same
# arguments"; the code itself is in the plan hash, and the tool checks it as before.
TOOL_SKIP_ARGS = {"publish_catalog": {"confirm"}, "create_pipeline": {"confirm_jobs"}}
# FOLLOW1: a dry run whose answer has no dry_run field is known by this field (publish_catalog answers its cards).
DRY_FIELD = {"publish_catalog": "products"}

_now: Callable[[], float] = time.time     # tests move the clock
_key_lock = threading.Lock()
_process_key: bytes | None = None

ORIGINALS: dict[str, Callable] = {}       # the tool functions as server.py defined them, for the tests


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


# ------------------------------------------------------------------ the form -------------------------------------------

class ConfirmForm(BaseModel):
    """What the client's form asks: one yes/no."""
    confirm: bool = Field(description="Create this in Fabric now")


# ------------------------------------------------------------------ facts from a dry run -------------------------------

_COUNTS = re.compile(r"(\d+) tables?, (\d+) with keys?, (\d+) relationships?")


def _summary_counts(dry: dict) -> dict:
    m = _COUNTS.search(str(dry.get("summary") or "").splitlines()[0] if dry.get("summary") else "")
    return {"tables": int(m.group(1)), "relationships": int(m.group(3))} if m else {}


def _canon(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _backend(dry: dict, args: dict) -> tuple[dict, dict]:
    would = dry.get("would") or ("update" if dry.get("exists") else "create")
    facts = {"item": str(args.get("name") or dry.get("name") or ""), "item_type": "API for GraphQL", "action": would,
             "workspace": str(args.get("workspace") or ""), "source": str(args.get("source") or ""),
             "counts": _summary_counts(dry)}
    plan = {"would": would, "rest": dry.get("rest"), "definition": dry.get("definition"), "changes": dry.get("changes")}
    return facts, plan


def _views(dry: dict, args: dict) -> tuple[dict, dict]:
    views = [v.get("name") for v in dry.get("views") or [] if isinstance(v, dict)]
    facts = {"items": views, "item_type": "T-SQL views", "action": "create or alter",
             "workspace": str(args.get("workspace") or ""), "source": str(args.get("source") or ""),
             "views_schema": str(dry.get("schema") or args.get("views_schema") or ""), "counts": {"views": len(views)}}
    plan = {"schema": dry.get("schema"), "schema_sql": dry.get("schema_sql"),
            "views": [{"name": v.get("name"), "sql": v.get("sql")} for v in dry.get("views") or [] if isinstance(v, dict)]}
    return facts, plan


# ------------------------------------------------------------------ FOLLOW1: the other creating tools ---------------

def _where(args: dict) -> dict:
    return {"workspace": str(args.get("workspace") or ""), "source": str(args.get("source") or "")}


def _named(dry: dict, key: str, fallback: str) -> str:
    item = dry.get(key)
    return str(item.get("name") or fallback) if isinstance(item, dict) else fallback


def _semantic_model(dry: dict, args: dict) -> tuple[dict, dict]:
    s = dry.get("summary") if isinstance(dry.get("summary"), dict) else {}
    action = "refresh" if dry.get("mode") == "refresh_only" else ("update" if dry.get("replaces") else "create")
    counts = {k: v for k, v in (("tables", s.get("tables")),
                                ("relationships", (s.get("relationships_active") or 0) + (s.get("relationships_inactive") or 0)
                                 if "relationships_active" in s else None),
                                ("measures", len(s["measures"]) if isinstance(s.get("measures"), list) else None)) if v is not None}
    facts = {"item": str(args.get("name") or ""), "item_type": "semantic model", "action": action, **_where(args), "counts": counts}
    plan = {"action": action, "rest": dry.get("rest"), "parts": dry.get("parts"), "omitted": dry.get("omitted"),
            "refresh": dry.get("refresh"), "replaces": dry.get("replaces")}
    return facts, plan


def _report(dry: dict, args: dict) -> tuple[dict, dict]:
    rep = dry.get("report") if isinstance(dry.get("report"), dict) else {}
    facts = {"item": str(args.get("name") or rep.get("name") or ""), "item_type": "Power BI report", "action": "create",
             "workspace": str(args.get("workspace") or ""), "source": "", "model": str(args.get("model") or ""),
             "counts": {"pages": rep.get("pages", 1), "visuals": len(rep.get("visuals") or [])}}
    plan = {"report": rep, "rest": dry.get("rest"), "parts": dry.get("parts")}   # not name_check: it holds the time of the check
    return facts, plan


def _ontology(dry: dict, args: dict) -> tuple[dict, dict]:
    s = dry.get("summary") if isinstance(dry.get("summary"), dict) else {}
    counts = {k: s[w] for k, w in (("entity types", "entity_types"), ("relationship types", "relationship_types")) if w in s}
    facts = {"item": str(args.get("name") or ""), "item_type": "ontology", "action": "create or update", **_where(args),
             "counts": counts}
    plan = {"summary": s, "rest": dry.get("rest"), "parts": dry.get("parts"), "omitted": dry.get("omitted")}
    return facts, plan


def _data_agent(dry: dict, args: dict) -> tuple[dict, dict]:
    agent = dry.get("agent") if isinstance(dry.get("agent"), dict) else {}
    counts = {**_summary_counts(dry), "example queries": len(agent.get("fewshots") or [])}
    facts = {"item": str(args.get("name") or agent.get("name") or ""), "item_type": "data agent", "action": "create or update",
             **_where(args), "counts": counts}
    plan = {"agent": agent, "rest": dry.get("rest"), "ontology": dry.get("ontology"), "semantic_model": dry.get("semantic_model"),
            "layer": dry.get("layer")}
    return facts, plan


def _silver(dry: dict, args: dict) -> tuple[dict, dict]:
    steps = [x for x in dry.get("steps") or [] if isinstance(x, dict)]
    facts = {"item": _named(dry, "notebook", str(args.get("name") or "")), "item_type": "notebook", "action": "create or update",
             **_where(args), "counts": {"silver tables": len(steps)}}
    plan = {"notebook": dry.get("notebook"), "rest": dry.get("rest"), "steps": steps}
    return facts, plan


def _gold(dry: dict, args: dict) -> tuple[dict, dict]:
    views = [x for x in dry.get("views") or [] if isinstance(x, dict)]
    facts = {"item": _named(dry, "notebook", str(args.get("name") or "")), "item_type": "notebook", "action": "create or update",
             **_where(args), "counts": {"gold views": len(views)}}
    plan = {"notebook": dry.get("notebook"), "rest": dry.get("rest"),
            "views": [{"name": v.get("name"), "sql": v.get("sql")} for v in views]}
    return facts, plan


def _pipeline(dry: dict, args: dict) -> tuple[dict, dict]:
    notebooks = [x for x in dry.get("notebooks") or [] if isinstance(x, dict)]
    pipeline = _named(dry, "pipeline", str(args.get("name") or ""))
    jobs = dry.get("jobs") if isinstance(dry.get("jobs"), dict) else {}
    counts = {"notebooks": len(notebooks), "data pipelines": 1}
    if jobs.get("run_once"):
        counts["runs"] = 1
    if jobs.get("schedule"):
        counts["schedules"] = 1
    facts = {"items": [str(n.get("name")) for n in notebooks] + [pipeline], "item_type": "items (notebooks and a data pipeline)",
             "action": "create or update", **_where(args), "counts": counts}
    plan = {"notebooks": [{k: v for k, v in n.items() if k != "omitted"} for n in notebooks], "pipeline": dry.get("pipeline"),
            "rest": dry.get("rest"), "jobs": {k: jobs.get(k) for k in ("run_once", "schedule", "confirm", "rest")} if jobs else None}
    return facts, plan


def _drift_monitor(dry: dict, args: dict) -> tuple[dict, dict]:
    if args.get("health_model"):                       # HL1: a semantic model and a report instead; the whole dry run
        facts = {"item": str(args.get("name") or ""), "item_type": "health model and report", "action": "create or update",
                 **_where(args), "counts": {}}
        return facts, {k: v for k, v in dry.items() if k not in ("note", "coverage")}
    names = [_named(dry, "notebook", str(args.get("name") or "")), _named(dry, "pipeline", f"{args.get('name')}_nightly")]
    counts = {"notebooks": 1, "data pipelines": 1, **({"schedules": 1} if args.get("schedule") else {})}
    facts = {"items": names, "item_type": "items (a notebook and a data pipeline)", "action": "create or update",
             **_where(args), "counts": counts}
    plan = {"notebook": dry.get("notebook"), "pipeline": dry.get("pipeline"), "schedule": dry.get("schedule") if args.get("schedule") else None,
            "alert": dry.get("alert"), "rest": dry.get("rest")}
    return facts, plan


def _catalog(dry: dict, args: dict) -> tuple[dict, dict]:
    products = [x for x in dry.get("products") or [] if isinstance(x, dict)]
    writes = dry.get("writes") or []
    facts = {"items": [str(x.get("name")) for x in products], "item_type": "data product cards", "action": "publish",
             **_where(args), "counts": {"data products": len(products), "writes": len(writes)}}
    plan = {"confirm": dry.get("confirm"), "writes": writes, "diff": dry.get("diff")}
    return facts, plan


OPT_IN: dict[str, Callable[[dict, dict], tuple[dict, dict]]] = {
    "create_backend": _backend,
    "create_views": _views,
    "create_semantic_model": _semantic_model,          # FOLLOW1, from here on
    "create_report": _report,
    "create_ontology": _ontology,
    "create_data_agent": _data_agent,
    "create_silver_notebook": _silver,
    "create_gold_views": _gold,
    "create_pipeline": _pipeline,
    "create_drift_monitor": _drift_monitor,
    "publish_catalog": _catalog,
}


# ------------------------------------------------------------------ what a dry run leaves out ---------------------------

_UNSHOWN: contextvars.ContextVar = contextvars.ContextVar("krusgraph_confirm_unshown", default=None)


def unshown(key: str, value) -> None:
    """What the write would send but the dry run's answer may leave out to fit (FOLLOW1): kept for the plan hash of
    this dry run. A no-op outside the dry run this module makes (switch off, a direct call, a write)."""
    held_now = _UNSHOWN.get()
    if held_now is not None:
        held_now[key] = value


def _dry_with_unshown(fn: Callable, kw: dict) -> tuple[str, dict]:
    mark_ = _UNSHOWN.set({})
    try:
        text = fn(**{**kw, "dry_run": True})
        return text, dict(_UNSHOWN.get() or {})
    finally:
        _UNSHOWN.reset(mark_)


def message(tool: str, facts: dict) -> str:
    """The form's text: what will be created and where. Names and counts only, never a row."""
    where = f"in workspace {facts.get('workspace')!r}" + (f" from source {facts['source']!r}" if facts.get("source") else "")
    counts = ", ".join(f"{v} {k}" for k, v in (facts.get("counts") or {}).items())
    if "items" in facts:
        names = facts["items"][:MAX_NAMES]
        more = len(facts["items"]) - len(names)
        listed = ", ".join(one_line(n) for n in names) + (f" and {more} more" if more > 0 else "")
        schema = f" in schema {facts.get('views_schema')!r}" if "views_schema" in facts else ""
        what = f"{facts['action']} {len(facts['items'])} {facts['item_type']}{schema}: {listed}"
    else:
        what = f"{facts['action']} the {facts['item_type']} {facts.get('item')!r}"
        if facts.get("model"):
            what += f" on the semantic model {facts['model']!r}"
    return (f"Krusgraph {tool} will {what}, {where}" + (f" ({counts})" if counts else "") +
            ". Nothing changes in Fabric unless you confirm.")


# ------------------------------------------------------------------ the token -----------------------------------------

def _key() -> bytes:
    global _process_key
    given = os.environ.get(KEY_ENV, "")
    if given.strip():
        return given.strip().encode("utf-8")
    with _key_lock:
        if _process_key is None:
            _process_key = secrets.token_bytes(32)
        return _process_key


def normalized_args(fn: Callable, args: dict, tool: str = "") -> str:
    """The call's arguments as one string: defaults filled in, keys sorted; dry_run, check, ctx and the token left out,
    and the tool's own confirm code (TOOL_SKIP_ARGS)."""
    sig = inspect.signature(fn)
    bound = {k: p.default for k, p in sig.parameters.items() if p.default is not inspect.Parameter.empty}
    bound.update(args)
    skip = _SKIP_ARGS | TOOL_SKIP_ARGS.get(tool, set())
    return _canon({k: v for k, v in bound.items() if k not in skip})


def plan_hash(plan: dict) -> str:
    return hashlib.sha256(_canon(plan).encode("utf-8")).hexdigest()


def _mac(tool: str, args_text: str, digest: str, expires: int) -> str:
    msg = "\n".join((TOKEN_PREFIX, tool, args_text, digest, str(expires))).encode("utf-8")
    return base64.urlsafe_b64encode(hmac.new(_key(), msg, hashlib.sha256).digest()).decode("ascii").rstrip("=")


def make_token(tool: str, args_text: str, digest: str) -> tuple[str, int]:
    expires = int(_now()) + TOKEN_SECONDS
    return f"{TOKEN_PREFIX}.{expires}.{_mac(tool, args_text, digest, expires)}", expires


def check_token(token: str, tool: str, args_text: str, digest: str) -> str | None:
    """None when the token holds for this tool, these arguments and this plan; else the reason in a word."""
    parts = (token or "").strip().split(".")
    if not token or not token.strip():
        return "missing"
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX or not token.isascii() or not re.fullmatch(r"[0-9]{1,12}", parts[1]):
        return "does_not_match"
    expires = int(parts[1])
    if not hmac.compare_digest(parts[2], _mac(tool, args_text, digest, expires)):
        return "does_not_match"
    if expires < _now() or expires > _now() + TOKEN_SECONDS + 60:
        return "expired"
    return None


def _digest(plan: dict, extra: dict) -> str:
    """The plan hash, with what the dry run left out of its answer (unshown) when there is any."""
    return plan_hash({**plan, "unshown": extra} if extra else plan)


def _iso(t: int) -> str:
    return datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ the client -----------------------------------------

def can_elicit(ctx) -> bool:
    """True when this call's client declared form elicitation and the request can carry the question: a 2026-07-28+
    request (InputRequiredResult) or an older one whose channel can send a server request."""
    if ctx is None:
        return False
    try:
        caps = ctx.client_capabilities
        el = caps.elicitation if caps is not None else None
        if el is None or (el.form is None and el.url is not None):
            return False
        from mcp.server.mcpserver.resolve import (
            _uses_input_required,  # the SDK's own version rule
        )
        if _uses_input_required(ctx.protocol_version):
            return True
        return bool(ctx.request_context.session.can_send_request)
    except Exception:  # noqa: BLE001 - no request context (a direct call): no form
        return False


# ------------------------------------------------------------------ the wrapper ----------------------------------------

def _loads(text) -> dict | None:
    try:
        data = json.loads(text) if isinstance(text, str) else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _dry_ok(data: dict | None, tool: str = "") -> bool:
    if not data or data.get("error") or data.get("kind"):
        return False
    if data.get("dry_run") is True:
        return True
    field = DRY_FIELD.get(tool)                       # FOLLOW1: publish_catalog's dry run has no dry_run field
    return bool(field) and "dry_run" not in data and field in data


def held(text) -> bool:
    """True for an answer of this module that wrote nothing (kinds not_confirmed and confirm_needed). False when off."""
    if not on() or not isinstance(text, str) or (f'"{NOT_CONFIRMED}"' not in text and f'"{CONFIRM_NEEDED}"' not in text):
        return False
    data = _loads(text)
    return bool(data) and data.get("kind") in (NOT_CONFIRMED, CONFIRM_NEEDED) and data.get("dry_run") is False


def opt_in(tool: str, fn: Callable) -> Callable:
    """server.py's registration hook: fn itself with the switch off (the listing and every answer as before), the
    confirmed-write version with it on."""
    ORIGINALS[tool] = fn
    return wrap(tool, fn) if on() and tool in OPT_IN else fn


# SWALL2: the two parameters wrap() adds. They are this module's own, not arguments of the tool: a card's buttons and
# words are made from the call without them (`confirmation` is an object of the SDK and has no JSON form).
ADDED = ("confirm_token", "confirmation")


def wrap(tool: str, fn: Callable) -> Callable:
    """fn (a creating tool taking dry_run and ctx, answering JSON text) with confirm_token and the elicited yes."""
    from mcp.server.elicitation import (
        AcceptedElicitation,
        CancelledElicitation,
        DeclinedElicitation,
        ElicitationResult,
    )
    from mcp.server.mcpserver import Context
    from mcp.server.mcpserver.resolve import Elicit, Resolve

    from . import tool_params as _p

    facts_of = OPT_IN[tool]
    sig = inspect.signature(fn, eval_str=True)
    own = [p for p in sig.parameters.values() if p.name != "ctx"]
    names = [p.name for p in own]

    def ask(**kw):
        """The resolver: an Elicit with what the dry run says, or None when no form is asked (a dry run, a check, a
        client without elicitation, or a dry run that did not answer as one: the tool body then answers)."""
        ctx = kw.pop("ctx", None)
        if kw.get("dry_run", True) or str(kw.get("check") or "").strip() or not can_elicit(ctx):
            return None
        try:
            dry = _loads(fn(**{**kw, "dry_run": True, "ctx": ctx}))
        except Exception:  # noqa: BLE001 - the body says what went wrong
            return None
        if not _dry_ok(dry, tool):
            return None
        facts, _plan = facts_of(dry, kw)
        return Elicit(message(tool, facts), ConfirmForm)

    ask.__signature__ = inspect.Signature(
        [inspect.Parameter(n, inspect.Parameter.KEYWORD_ONLY) for n in names]
        + [inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, annotation=Context)])
    ask.__annotations__ = {"ctx": Context, "return": Elicit[ConfirmForm] | None}
    ask.__name__ = ask.__qualname__ = f"confirm_{tool}"
    ask.__module__ = __name__

    def held_answer(kind: str, facts: dict, **extra) -> str:
        return json.dumps({"kind": kind, "dry_run": False, "would_create": facts, **extra}, indent=2)

    def wrapper(**kw):
        ctx = kw.get("ctx")
        token = str(kw.pop("confirm_token", "") or "")
        outcome = kw.pop("confirmation", None)
        if str(kw.get("check") or "").strip():
            return fn(**kw)
        if kw.get("dry_run", True):
            if can_elicit(ctx):
                return fn(**kw)
            text, extra = _dry_with_unshown(fn, kw)
            dry = _loads(text)
            if not _dry_ok(dry, tool):
                return text
            facts, plan = facts_of(dry, kw)
            tok, expires = make_token(tool, normalized_args(fn, kw, tool), _digest(plan, extra))
            dry["confirm_token"] = tok
            dry["confirm_expires_at"] = _iso(expires)
            # FOLLOW1: publish_catalog's dry run has a confirm of its own (the hash of its writes); the sentence goes
            # next to it instead of over it.
            dry["confirm" if "confirm" not in dry else "confirm_step"] = (f"Show the user what would be created ({message(tool, facts)}) On their yes, call {tool} "
                              f"again with the same arguments, dry_run=false and this confirm_token. It holds for "
                              f"{TOKEN_SECONDS // 60} minutes and for these arguments only.")
            return json.dumps(dry, indent=2, default=str)
        # dry_run=false
        if isinstance(outcome, (DeclinedElicitation, CancelledElicitation)) or (
                isinstance(outcome, AcceptedElicitation) and isinstance(outcome.data, ConfirmForm)):
            if isinstance(outcome, AcceptedElicitation) and outcome.data.confirm:
                return fn(**kw)
            action = outcome.action if not isinstance(outcome, AcceptedElicitation) else "accept without confirm"
            dry = _loads(fn(**{**kw, "dry_run": True}))
            facts = facts_of(dry, kw)[0] if _dry_ok(dry, tool) else {"workspace": str(kw.get("workspace") or "")}
            return held_answer(NOT_CONFIRMED, facts, answer=action,
                               message="Nothing was created or changed in Fabric: the user did not confirm.",
                               hint=f"Ask the user what to change, or call {tool} again with dry_run=false when they want it.")
        text, extra = _dry_with_unshown(fn, kw)
        dry = _loads(text)
        if not _dry_ok(dry, tool):
            return text                                    # the dry run's own refusal or error stands
        facts, plan = facts_of(dry, kw)
        reason = check_token(token, tool, normalized_args(fn, kw, tool), _digest(plan, extra))
        if reason is None:
            return fn(**kw)
        words = {"missing": "no confirm_token was given",
                 "expired": "the confirm_token has expired",
                 "does_not_match": "the confirm_token is for other arguments, another tool or a plan that has changed"}
        return held_answer(CONFIRM_NEEDED, facts, reason=reason,
                           message=f"Nothing was created or changed in Fabric: {words[reason]}. {message(tool, facts)}",
                           hint=f"Call {tool} with dry_run=true, show the user what it would create, and on their yes call "
                                f"it again with the same arguments, dry_run=false and the confirm_token of that dry run.")

    params = own + [
        inspect.Parameter("confirm_token", inspect.Parameter.KEYWORD_ONLY, default="", annotation=_p.ConfirmToken),
        inspect.Parameter("confirmation", inspect.Parameter.KEYWORD_ONLY, default=None,
                          annotation=Annotated[ElicitationResult[ConfirmForm], Resolve(ask)]),
        inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, default=None, annotation=Context)]
    params = [p.replace(kind=inspect.Parameter.KEYWORD_ONLY) for p in params]
    wrapper.__signature__ = inspect.Signature(params, return_annotation=sig.return_annotation)
    wrapper.__annotations__ = {p.name: p.annotation for p in params} | {"return": sig.return_annotation}
    wrapper.__name__ = getattr(fn, "__name__", tool)
    wrapper.__qualname__ = wrapper.__name__
    wrapper.__doc__ = fn.__doc__
    wrapper.__module__ = getattr(fn, "__module__", __name__)
    return wrapper

