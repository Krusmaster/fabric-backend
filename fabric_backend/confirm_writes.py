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

A tool opts in through OPT_IN (its name -> the function that reads the dry run's facts and plan). Today
create_backend and create_views; the other creating tools can be added the same way.
"""
from __future__ import annotations

import base64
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

SWITCH = "KRUSGRAPH_CONFIRM_WRITES"
KEY_ENV = "KRUSGRAPH_CONFIRM_KEY"
TOKEN_SECONDS = 15 * 60
TOKEN_PREFIX = "kgc1"
NOT_CONFIRMED = "not_confirmed"
CONFIRM_NEEDED = "confirm_needed"
MAX_NAMES = 12                 # names listed in the form; more are counted
_ON = {"1", "true", "yes", "on"}
_SKIP_ARGS = {"dry_run", "check", "ctx", "confirm_token", "confirmation"}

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


OPT_IN: dict[str, Callable[[dict, dict], tuple[dict, dict]]] = {
    "create_backend": _backend,
    "create_views": _views,
}


def message(tool: str, facts: dict) -> str:
    """The form's text: what will be created and where. Names and counts only, never a row."""
    where = f"in workspace {facts.get('workspace')!r}" + (f" from source {facts['source']!r}" if facts.get("source") else "")
    counts = ", ".join(f"{v} {k}" for k, v in (facts.get("counts") or {}).items())
    if "items" in facts:
        names = facts["items"][:MAX_NAMES]
        more = len(facts["items"]) - len(names)
        listed = ", ".join(names) + (f" and {more} more" if more > 0 else "")
        what = f"{facts['action']} {len(facts['items'])} {facts['item_type']} in schema {facts.get('views_schema')!r}: {listed}"
    else:
        what = f"{facts['action']} the {facts['item_type']} {facts.get('item')!r}"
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


def normalized_args(fn: Callable, args: dict) -> str:
    """The call's arguments as one string: defaults filled in, keys sorted; dry_run, check, ctx and the token left out."""
    sig = inspect.signature(fn)
    bound = {k: p.default for k, p in sig.parameters.items() if p.default is not inspect.Parameter.empty}
    bound.update(args)
    return _canon({k: v for k, v in bound.items() if k not in _SKIP_ARGS})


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
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX or not parts[1].isdigit():
        return "does_not_match"
    expires = int(parts[1])
    if not hmac.compare_digest(parts[2], _mac(tool, args_text, digest, expires)):
        return "does_not_match"
    if expires < _now() or expires > _now() + TOKEN_SECONDS + 60:
        return "expired"
    return None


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


def _dry_ok(data: dict | None) -> bool:
    return bool(data) and data.get("dry_run") is True and not data.get("error") and not data.get("kind")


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
        if not _dry_ok(dry):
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
            text = fn(**kw)
            dry = _loads(text)
            if not _dry_ok(dry) or can_elicit(ctx):
                return text
            facts, plan = facts_of(dry, kw)
            tok, expires = make_token(tool, normalized_args(fn, kw), plan_hash(plan))
            dry["confirm_token"] = tok
            dry["confirm_expires_at"] = _iso(expires)
            dry["confirm"] = (f"Show the user what would be created ({message(tool, facts)}) On their yes, call {tool} "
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
            facts = facts_of(dry, kw)[0] if _dry_ok(dry) else {"workspace": str(kw.get("workspace") or "")}
            return held_answer(NOT_CONFIRMED, facts, answer=action,
                               message="Nothing was created or changed in Fabric: the user did not confirm.",
                               hint=f"Ask the user what to change, or call {tool} again with dry_run=false when they want it.")
        text = fn(**{**kw, "dry_run": True})
        dry = _loads(text)
        if not _dry_ok(dry):
            return text                                    # the dry run's own refusal or error stands
        facts, plan = facts_of(dry, kw)
        reason = check_token(token, tool, normalized_args(fn, kw), plan_hash(plan))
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

