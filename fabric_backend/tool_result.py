"""Round MCPERR1: two protocol details of a tool call, each behind its own operator switch, both off by default.

KRUSGRAPH_TOOL_IS_ERROR=1: a tool answer that is a failure is returned as a CallToolResult with `isError: true`, as
the MCP specification asks for a tool execution error (server/tools, "Error Handling": errors in the tool's own
execution go in the result with isError true, so that the model sees them and can correct itself). The text is the
same JSON as before, `{error, kind, hint}` and whatever else the answer holds, so a client that reads only the text
sees no difference. A failure is an answer whose top level has `error` and a `kind` in FAILURE_KINDS. An answer that
asks a person for a decision is not a failure and is never marked: a consent answer (an administrator grants a
permission), a paid-plan or trial answer, `would_remove` (an update would drop relationships; the person decides), a
schema choice (`schema_ambiguous`, `choose_schema`), a gate (`gate`) and any dry run (`dry_run: true`). A kind not
listed is not marked either, so a new kind changes nothing until it is added here on purpose.

KRUSGRAPH_PROGRESS=1: a long call sends `notifications/progress` through the SDK's Context.report_progress, and only
when the client's request carried a progressToken; without one nothing is sent and nothing else changes. The messages
are step names and counts ("3 of 12 keys and relationships counted"), never a row value or a name from the data.
Progress only goes up (the specification: "The progress value MUST increase with each notification"); a report that
would not raise it is dropped.

With both switches off, every answer is byte for byte as before: `serve` hands back the SDK's own result and
`registered` sets no reporter. Sources: the MCP specification, server/tools (Error Handling) and basic/utilities/progress; the python-sdk's
Context.report_progress, which is itself a no-op without a token.
"""
from __future__ import annotations

import contextvars
import functools
import inspect
import json
import os

IS_ERROR = "KRUSGRAPH_TOOL_IS_ERROR"
PROGRESS = "KRUSGRAPH_PROGRESS"
_ON = {"1", "true", "yes", "on"}

# The kinds that mean the call could not do what it was asked: the codes errors.explain answers with, the server's
# own refusals (limits.py, demo_capacity.py) and the few tools that answer a failure themselves.
FAILURE_KINDS = frozenset({
    "sign_in", "mfa", "sql_sign_in", "no_access", "not_found", "schema_not_found", "table_not_found", "column_not_found",
    "capacity", "capacity_starting", "source_not_ready", "timeout", "time_limit", "unreachable", "throttled",
    "rate_limited", "fabric_unavailable", "fabric_error", "fabric_refused", "feature_disabled", "sql_error",
    "unsupported", "bad_input", "bad_request", "invalid_query", "read_only", "already_exists", "server_config",
    "unexpected", "internal",
})

# Answers that carry `error` and `kind` but ask a person for a decision; never marked (listed for the tests and docs).
DECISION_KINDS = frozenset({"consent", "upgrade", "trial_refused", "would_remove", "schema_ambiguous"})


def _on(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _ON


def is_error_on() -> bool:
    return _on(IS_ERROR)


def progress_on() -> bool:
    return _on(PROGRESS)


def is_failure(answer) -> bool:
    """True for a tool answer (dict, or its JSON text) that is a failure as the module docstring says."""
    if isinstance(answer, str):
        if not answer.lstrip().startswith("{"):
            return False
        try:
            answer = json.loads(answer)
        except ValueError:
            return False
    if not isinstance(answer, dict):
        return False
    if answer.get("dry_run") is True or "gate" in answer or "choose_schema" in answer:
        return False
    return bool(answer.get("error")) and answer.get("kind") in FAILURE_KINDS


def _answer_of(result):
    """The answer a CallToolResult holds: its last text part (the JSON comes after any lead), else its
    structuredContent (unwrapped from the SDK's {"result": text} for a tool that returns text)."""
    for part in reversed(getattr(result, "content", None) or []):
        text = getattr(part, "text", None)
        if isinstance(text, str):
            return text
    sc = getattr(result, "structured_content", None)
    if isinstance(sc, dict) and set(sc) == {"result"}:
        return sc["result"]
    return sc


def mark(result):
    """The result with isError true when it is a failure; any other result unchanged (the same object)."""
    from mcp.types import CallToolResult, TextContent
    if isinstance(result, str):
        return CallToolResult(content=[TextContent(type="text", text=result)], is_error=True) if is_failure(result) else result
    if isinstance(result, CallToolResult):
        if not result.is_error and is_failure(_answer_of(result)):
            return result.model_copy(update={"is_error": True})
    return result


# --- progress --------------------------------------------------------------------------------------------------------

_REPORTER: contextvars.ContextVar = contextvars.ContextVar("krusgraph_progress", default=None)


def progress_token(ctx):
    """The progressToken of the request behind `ctx`, or None (no context, no meta, no token). Reads the SDK 2.x meta
    (a dict with progress_token) and the 1.x one (an object with progressToken)."""
    if ctx is None:
        return None
    try:
        meta = getattr(ctx.request_context, "meta", None)
    except (AttributeError, LookupError, ValueError):
        return None
    if meta is None:
        return None
    for key in ("progress_token", "progressToken"):
        value = meta.get(key) if isinstance(meta, dict) else getattr(meta, key, None)
        if value is not None:
            return value
    return None


class _Reporter:
    """One call's progress: sends through ctx.report_progress, only upward, never raising."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.last = None

    def send(self, progress: float, total: float | None, message: str) -> None:
        if self.last is not None and progress <= self.last:
            return
        self.last = progress
        fn = getattr(self.ctx, "report_progress", None)
        if fn is None:
            return
        try:
            if inspect.iscoroutinefunction(fn):
                from anyio import from_thread                  # the SDK runs a sync tool in a worker thread
                from_thread.run(fn, progress, total, message)
            else:
                fn(progress, total, message)
        except Exception:                                      # noqa: BLE001 - progress never breaks a call
            pass


def begin(ctx):
    """Start a call's progress: a reporter when the switch is on and the request has a progressToken. The return value
    goes to end()."""
    if not progress_on() or progress_token(ctx) is None:
        return None
    return _REPORTER.set(_Reporter(ctx))


def end(mark_) -> None:
    if mark_ is not None:
        _REPORTER.reset(mark_)


def report(progress: float, total: float | None, message: str) -> None:
    """Report a step of the current call; a no-op without a reporter (switch off, no token, not inside a tool call)."""
    reporter = _REPORTER.get()
    if reporter is not None:
        reporter.send(progress, total, message)


def active() -> bool:
    return _REPORTER.get() is not None


def counted(what: str):
    """An on_step(done, total) callback for evidence.validate that reports "<done> of <total> <what>", or None when
    there is no reporter (so the caller passes nothing and runs as before)."""
    if not active():
        return None

    def on_step(done: int, total: int) -> None:
        report(done, total, f"{done} of {total} {what}")
    return on_step


# The steps of a creating tool, the same four for each, so that progress keeps one total across the helpers.
CREATE_TOTAL = 4
PLAN_READ, DEFINITION_BUILT, SENDING, ANSWERED = 1, 2, 3, 4
CREATE_STEPS = {PLAN_READ: "plan read", DEFINITION_BUILT: "definition built", SENDING: "sending to Fabric",
                ANSWERED: "Fabric answered"}


def create_step(step: int) -> None:
    report(step, CREATE_TOTAL, CREATE_STEPS[step])


# --- registration ----------------------------------------------------------------------------------------------------

def registered(fn):
    """The form of a tool the MCP server registers: the progress reporter for the call (KRUSGRAPH_PROGRESS with a
    progressToken), set inside the call so that the tool's own thread sees it. Without one the tool runs as before. The
    signature stays the tool's (functools.wraps), so the schema and the ctx injection are unchanged."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        token = begin(kwargs.get("ctx"))
        try:
            return fn(*args, **kwargs)
        finally:
            end(token)
    return wrapper


def serve(server) -> None:
    """isError on the server's tools/call (KRUSGRAPH_TOOL_IS_ERROR, read at every call): the SDK builds the result as
    before, text and structuredContent included, and a failure gets is_error true on top. Marking the finished result
    keeps structuredContent exactly what the SDK made of the answer."""
    call = server.call_tool

    async def call_tool(name, arguments, context=None):
        result = await call(name, arguments, context)
        return mark(result) if is_error_on() else result

    server.call_tool = call_tool


# The card's sentence for a button whose call answered isError (mcp_apps.CALL_JS): the answer's own `error`, so the
# card does not say "no reason given" for a JSON answer. Added to the card's script only when KRUSGRAPH_TOOL_IS_ERROR=1.
CARD_ERROR_JS = r"""
  function toolErrorText(r) {
    var t = resultText(r), d = parseJson(t);
    if (isObj(d) && typeof d.error === "string" && d.error.trim()) return d.error.trim();
    return t;
  }
"""
