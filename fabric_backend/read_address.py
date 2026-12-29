"""Round MCPRO1 (22 December 2026): a read-only MCP address, /mcp/read, for agents a customer builds themselves.

Why: at /mcp a creating tool answers with a dry run and changes Fabric only with dry_run=false, a parameter the model
sets itself. In Claude, the client asking the person before a tool runs is the human confirmation. An agent a customer
builds (for example in Azure AI Foundry or Copilot Studio) may run with tool approvals off. So agents get an address
where nothing can be created: no tool there writes to Fabric, and none returns row values.

What the address is:
- The same server process, the same tool functions (so the same rate limits, entitlements and usage records), the same
  sign-in and the same token check as /mcp: the same audience, consent and scopes, and no new Entra permission
  (server.build_app routes it through the guard in front of /mcp and serves the same protected resource metadata).
- Its own MCP server object (`make`), sharing the tool, prompt and resource managers of /mcp, with its own name and
  instructions that say it is read-only. /mcp itself is not touched: its tools/list, instructions and answers are as
  before.
- tools/list: the tools /mcp lists, keeping only those `why_not` serves, with the row-value flags taken out of their
  input schemas.
- tools/call of a tool that is not served here (a creating tool, sample_rows, query_graphql) answers kind
  not_available_here; for a creating tool with a link to the Krusgraph app at /app, where the dry run and a person's
  confirmation come first. A row-value flag set to true is refused the same way. A name no server defines gets the
  SDK's own "Unknown tool" error, as at /mcp.
- start, the guided path, is served without its dry-run and create steps (START_APP_STEPS) and without its create and
  confirm parameters: a call that asks for them answers like a refused create, and a served step's actions and `after`
  lead to /app instead of to a dry run.
- SEC4b: a row-value flag sent with any value but false or null (a text "true" too) is refused as true is, and the
  parameters the listing leaves out are never passed on to the tool. With KRUSGRAPH_READ_NO_SYNC=1 (hardening.py, off
  by default) the sync parameters (sync_sql_endpoint, refresh_metadata) are left out too. The protection is the
  address: the same sign-in and token work at /mcp, where the creating tools are.
- Every answer is given as KRUSGRAPH_NO_ROW_VALUES=1 gives it (switches.without_row_values): row lists become their
  count, a quoted value in an error or hint becomes "…", and next_steps that point at a tool not served here are dropped.

Which tools are served is read from the code's own metadata, never listed here by hand (`why_not`):
- creating: switches.creates, the selection KRUSGRAPH_READ_ONLY=1 makes for the whole server, reused per address (kind CREATES in tool_status.py, or the tool's
  annotations say read_only_hint=False);
- unclassified: a tool without a status in tool_status.py, a kind other than reads or draft, or annotations that do not
  say read_only_hint=True. Such a tool is left out (fail closed); tests/test_mcpro1_read_address.py fails until it is
  classified;
- row values: switches.ROW_VALUE_TOOLS (sample_rows) and ROW_VALUE_ANSWERS below (query_graphql: its answer is the
  rows a GraphQL query returns).
"""
from __future__ import annotations

import copy
import json
import re

from . import switches, tool_status

PATH = "/mcp/read"
NAME = "fabric-backend-read-only"
TITLE = "Krusgraph (read-only)"
KIND = "not_available_here"
ROW_VALUE_ANSWERS = ("query_graphql",)        # a tool whose answer is the rows of a query it runs
ROW_VALUE_TOOLS = tuple(switches.ROW_VALUE_TOOLS) + ROW_VALUE_ANSWERS
# Parameters that, set to true, would put values or personal-data columns into an answer. They are taken out of the
# listed input schemas, and a call that sets one to true is refused. Default false everywhere (tool_params.py).
ROW_VALUE_FLAGS = ("show_personal_data",)
CREATES, ROW_VALUES, UNCLASSIFIED = "creates", "row_values", "unclassified"
# The guided path (start) is served, without the part that builds: its create and confirm parameters are taken out of
# the listing, and its dry-run and create steps are not offered. A call that asks for one answers as a create does
# (kind not_available_here, with the link to /app); a served step loses the actions and the `after` that lead there.
START = "start"
START_CREATE_PARAMS = ("create", "confirm")
START_APP_STEPS = ("dry_run", "create", "done")

INSTRUCTIONS = (
    "Krusgraph's read-only address, " + PATH + ", meant for agents you build yourself. It is the same server and the "
    "same Microsoft sign-in as /mcp, with only the tools that read names and counts or write drafts: no tool here "
    "creates or changes anything in Microsoft Fabric, sample_rows and query_graphql are not here, show_personal_data "
    "is not offered, and row values are taken out of the answers (lists of rows become their count). A creating tool "
    "called by name answers kind " + KIND + " with a link to the Krusgraph app (/app), where the dry run and a "
    "person's confirmation come first; start, the guided path, stops before its dry run and Create step and points to "
    "/app for them. The usual order: list_workspaces, list_sources, plan_backend (proposes keys and "
    "relationships), validate_plan (counts keys and references against the rows), then the drafts. Every inferred key "
    "or relationship carries the rule that produced it; ambiguous columns are reported, never guessed. A call that "
    "cannot be completed answers with error, kind and hint.")


def _annotation(annotations, field: str):
    return getattr(annotations, field, None) if annotations is not None else None


def why_not(name: str, annotations=None) -> str | None:
    """None when the read address serves this tool; else creates, row_values or unclassified."""
    if switches.creates(name, annotations):
        return CREATES
    status = tool_status.STATUS.get(name)
    if status is None or status.kind not in (tool_status.READS, tool_status.DRAFT):
        return UNCLASSIFIED
    if _annotation(annotations, "read_only_hint") is not True:
        return UNCLASSIFIED
    if name in ROW_VALUE_TOOLS:
        return ROW_VALUES
    return None


def served(name: str, annotations=None) -> bool:
    return why_not(name, annotations) is None


def app_link() -> str | None:
    """The Krusgraph app's address when this server signs people in to it (ways_in.app_linked), else None."""
    from . import errors, ways_in
    try:
        return errors.site_origin() + "/app" if ways_in.app_linked() else None
    except Exception:  # noqa: BLE001 — a link is a convenience; the refusal stands without it
        return None


def _place(arguments: dict) -> dict:
    """The place a call named (workspace, source, schema), as names, so the person can pick the same one in /app."""
    out = {}
    for k in ("workspace", "source", "schema"):
        v = arguments.get(k) if isinstance(arguments, dict) else None
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()[:128]
    return out


def refusal(name: str, reason: str, arguments: dict | None = None, flag: str | None = None) -> dict:
    """The plain refusal of a call this address does not serve: {error, kind, hint}, and for a create the app's link."""
    arguments = arguments or {}
    if flag:
        body = {"error": f"{flag}=true is not available at {PATH}: this address never returns row values or "
                         "personal-data columns.",
                "kind": KIND,
                "hint": f"Call {name} without {flag}; personal-data columns stay masked or left out."}
        return body
    if reason == CREATES:
        link = app_link()
        body = {"error": f"{name} is not available at {PATH}: this address is read-only and nothing here creates or "
                         "changes anything in Fabric.",
                "kind": KIND,
                "hint": ("Open the Krusgraph app, pick the same workspace, source and schema, and run the dry run there; "
                         "it creates only after a person confirms the names." if link else
                         "Creating is done by a person, from the Krusgraph app or from an MCP client at /mcp that asks "
                         "before each tool call; this address only reads and drafts.")}
        if link:
            body["open_in_app"] = link
        place = _place(arguments)
        if place:
            body["place"] = place
        return body
    what = "returns row values" if reason == ROW_VALUES else "is not classified as reading"
    return {"error": f"{name} is not available at {PATH}: it {what}, and this address serves only tools that read "
                     "names and counts or write drafts.",
            "kind": KIND,
            "hint": "tools/list at this address shows the tools it offers."}


def _hidden_params(name: str) -> tuple:
    from . import hardening
    sync = hardening.SYNC_PARAMS if hardening.read_no_sync() else ()    # SEC4b: KRUSGRAPH_READ_NO_SYNC, off by default
    return ROW_VALUE_FLAGS + (START_CREATE_PARAMS if name == START else ()) + sync


def row_value_flag(arguments) -> str | None:
    """The first row-value flag the call sends with any value other than false or null (SEC4b: a text "true", 1 or
    "yes" is refused as true is, since the tool's own argument model would read it as true). The listing offers none
    of these parameters here, so no call made from the listing sends one."""
    a = arguments if isinstance(arguments, dict) else {}
    return next((f for f in ROW_VALUE_FLAGS if f in a and a[f] is not None and a[f] is not False), None)


def listed_tool(tool):
    """A tool as the read address lists it: a copy, with the row-value flags (and start's create and confirm) taken out
    of its input schema. The original (the one /mcp lists) is never changed."""
    hidden = _hidden_params(tool.name)
    schema = getattr(tool, "input_schema", None)
    props = (schema or {}).get("properties") if isinstance(schema, dict) else None
    if not props or not any(f in props for f in hidden):
        return tool
    schema = copy.deepcopy(schema)
    for f in hidden:
        schema["properties"].pop(f, None)
    if isinstance(schema.get("required"), list):
        schema["required"] = [r for r in schema["required"] if r not in hidden]
    return tool.model_copy(update={"input_schema": schema})


def _start_step(arguments) -> str:
    v = (arguments or {}).get("step") if isinstance(arguments, dict) else None
    return v.strip().lower() if isinstance(v, str) else ""


def start_refused(arguments: dict) -> bool:
    """A start call that asks for building: a dry-run or create step, a list of names to create, or confirm."""
    a = arguments if isinstance(arguments, dict) else {}
    return _start_step(a) in START_APP_STEPS or bool(a.get("create")) or a.get("confirm") is True


def start_refusal(arguments: dict) -> dict:
    """The create refusal's shape for the guided path's dry run and Create: they are in /app."""
    body = refusal(START, CREATES, arguments)
    body["error"] = (f"The dry run and Create steps of {START} are not available at {PATH}: this address is read-only "
                     "and nothing here creates or changes anything in Fabric.")
    return body


def _leads_to_building(action) -> bool:
    if not isinstance(action, dict):
        return False
    tool = action.get("tool")
    if isinstance(tool, str) and not served(tool, _annotations(tool)):
        return True
    return tool == START and start_refused(action.get("arguments"))


def start_answer(text, arguments: dict):
    """A served start step as this address gives it: no action or `after` that leads to a dry run or Create; where
    one was, `after` is the pointer to /app (the create refusal's shape)."""
    try:
        body = json.loads(text)
    except (TypeError, ValueError):
        return text
    if not isinstance(body, dict):
        return text
    dropped = False
    if isinstance(body.get("actions"), list):
        kept = [a for a in body["actions"] if not _leads_to_building(a)]
        dropped = len(kept) != len(body["actions"])
        body["actions"] = kept
    if _leads_to_building(body.get("after")):
        body.pop("after")
        dropped = True
    if dropped:
        place = {k: body.get(k) or (arguments or {}).get(k) for k in ("workspace", "source", "schema")}
        body["after"] = start_refusal({k: v for k, v in place.items() if isinstance(v, str)})
    return json.dumps(body, indent=2, ensure_ascii=False, default=str)


_HOSTED: dict = {}                            # name -> annotations of the /mcp server's tools, filled by make()


def _annotations(name: str):
    """The tool's annotations as the /mcp server registered them (switches.KNOWN also holds the local server's)."""
    return _HOSTED[name] if name in _HOSTED else switches.KNOWN.get(name)


def _keep_step(name) -> bool:
    return not isinstance(name, str) or served(name, _annotations(name))


def answer_text(text):
    """An answer as this address gives it: without row values, and without next steps to tools not served here."""
    return switches.without_row_values(text, _keep_step)


LOGINS = ("cost_sweep",)                      # SWALL3: the tools whose answer names who signs in to a SQL endpoint


def _strings(v, change):
    """`v` with every text in it given to `change` (the names of fields stay)."""
    if isinstance(v, dict):
        return {k: _strings(x, change) for k, x in v.items()}
    if isinstance(v, list):
        return [_strings(x, change) for x in v]
    return change(v) if isinstance(v, str) else v


def _login_names(v) -> set:
    if isinstance(v, dict):
        own = {v["login_name"]} if isinstance(v.get("login_name"), str) else set()
        return own.union(*(_login_names(x) for x in v.values()))
    return set().union(*(_login_names(x) for x in v)) if isinstance(v, list) else set()


_AS_LOGIN = re.compile(r"\bas login (.+?), program ")          # the sentence of rule R1 (sweep_readers)


def without_logins(text):
    """SWALL3: cost_sweep as this address gives it: a sign-in name (often a person's address) is "user 1", "user 2" ...
    wherever the answer writes it, in the readers' rows and in the sentences (also when a long answer lost the rows).
    The rule needs who is who, not the name. What has no login stays "(no login)"."""
    from .sweep_readers import NO_LOGIN
    if not isinstance(text, str):
        return text
    try:
        body = json.loads(text)
    except ValueError:
        body = text
    names: set = _login_names(body)
    _strings(body, lambda s: names.update(_AS_LOGIN.findall(s)) or s)
    names = sorted(names - {NO_LOGIN, ""})
    if not names:
        return text
    number = {n: f"user {i}" for i, n in enumerate(names, 1)}
    found = re.compile(r"(?<![\w@.-])(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w@-])")
    body = _strings(body, lambda s: found.sub(lambda m: number[m.group(0)], s))
    return body if isinstance(body, str) else json.dumps(body, indent=2, ensure_ascii=False, default=str)


def make(main):
    """The MCP server object behind /mcp/read: its own name and instructions, the tools, prompts and resources of
    `main` (the /mcp server), a filtered tools/list and a guarded tools/call. `main` is not changed."""
    from mcp.server.mcpserver import MCPServer
    from mcp.types import CallToolResult, TextContent

    low = main._lowlevel_server
    read = MCPServer(NAME, title=TITLE, version=low.version, instructions=INSTRUCTIONS)
    # DEPLOY2: the low-level server's `extensions` is the advertised {identifier: settings} map, not the Extension
    # objects MCPServer(extensions=...) takes; passing it made the start fail with KRUSGRAPH_MCP_APPS=1 (production).
    # The extension's tools and resources are /mcp's own managers, shared below, so only the advertisement is copied.
    read._lowlevel_server.extensions.update(getattr(low, "extensions", None) or {})
    read._tool_manager = main._tool_manager
    _HOSTED.update({t.name: t.annotations for t in main._tool_manager.list_tools()})
    read._prompt_manager = main._prompt_manager
    read._resource_manager = main._resource_manager

    async def list_tools():
        tools = await main.list_tools()                   # the same listing /mcp gives (SM4, IGF1), then the filter
        return [listed_tool(t) for t in tools if served(t.name, t.annotations)]

    async def call_tool(name, arguments, context=None):
        tool = main._tool_manager.get_tool(name)
        if tool is None:                                  # no server defines it: the SDK's own Unknown tool error
            return await main._tool_manager.call_tool(name, arguments, context, convert_result=True)
        reason = why_not(name, tool.annotations)
        flag = row_value_flag(arguments)
        body = None
        if reason or flag:
            body = refusal(name, reason, arguments, flag=None if reason else flag)
        elif name == START and start_refused(arguments):
            body = start_refusal(arguments)
        if body is not None:
            return CallToolResult(content=[TextContent(type="text", text=json.dumps(body, indent=2))], is_error=True)
        hidden = _hidden_params(name)                     # what the listing leaves out is never passed on
        arguments = {k: v for k, v in (arguments or {}).items() if k not in hidden}
        from . import stuck                               # COACH1: what may be offered at this address
        mark = stuck.READ_ADDRESS.set(True)
        try:
            result = await main._tool_manager.call_tool(name, arguments, context, convert_result=True)
        finally:
            stuck.READ_ADDRESS.reset(mark)
        first = (lambda t: start_answer(t, arguments)) if name == START else without_logins if name in LOGINS else None
        result = _filtered(result, first)
        from . import tool_result                         # MCPERR1: isError as on /mcp, KRUSGRAPH_TOOL_IS_ERROR=1 only
        return tool_result.mark(result) if tool_result.is_error_on() else result

    read.list_tools = list_tools
    read.call_tool = call_tool
    return read


def _filtered(result, first=None):
    """A CallToolResult with each text part (after `first`, when given) and the structured content passed through
    answer_text."""
    content = getattr(result, "content", None)
    if content is None:
        return result
    parts = []
    for part in content:
        text = getattr(part, "text", None)
        if isinstance(text, str):
            part = part.model_copy(update={"text": answer_text(first(text) if first else text)})
        parts.append(part)
    update = {"content": parts}
    sc = getattr(result, "structured_content", None)
    if isinstance(sc, dict):
        try:
            raw = json.dumps(sc, default=str)
            update["structured_content"] = json.loads(answer_text(first(raw) if first else raw))
        except ValueError:
            update["structured_content"] = None
    return result.model_copy(update=update)
