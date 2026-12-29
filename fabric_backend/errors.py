"""Tool errors a user can act on.

Every MCP tool runs inside `safe()`. Whatever Fabric, Entra or the SQL endpoint throws is turned into one JSON
answer with three keys: `error` (what happened, in plain words), `kind` (a stable code) and `hint` (what to do
next). Nothing else leaves the server: no tokens, no request headers, no stack traces. Fabric's own message is
quoted only after `scrub()`, which strips anything that looks like a bearer token and caps the length.

Kinds: sign_in, consent, no_access, not_found, capacity, source_not_ready, schema_not_found, table_not_found,
column_not_found, sql_sign_in, timeout, unreachable, throttled, fabric_unavailable, unsupported, bad_input, server_config,
fabric_error, sql_error, unexpected, feature_disabled, fabric_refused, already_exists; and two the server's own tool wrapper answers with: rate_limited (limits.py, with
retry_after in seconds) and upgrade (entitlements.py, off unless KRUSGRAPH_ENTITLEMENTS=1); and capacity_starting, with
retry_after, when the operator's demo capacity was asleep and this call started it (demo_capacity.py, CA1, off unless
KRUSGRAPH_DEMO_CAPACITY_ID is set).
"""
from __future__ import annotations

import contextvars
import functools
import inspect
import json
import os
import re
import socket

_TOKEN = re.compile(r"(?:eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}|[Bb]earer\s+[A-Za-z0-9._~+/=-]{8,})")
_HEADERISH = re.compile(r"(?i)(authorization|x-fabric-sql-token|client_secret|secret)\s*[:=]\s*[^\n]+")
MAX = 300

HINTS = {
    "sign_in": "Sign in again in your MCP client (in Claude: Customize → Connectors → Yours → Reconnect). The sign-in has expired or was rejected.",
    "consent": ("A Microsoft Entra administrator can approve the app once for everyone. Then sign in again (in Claude: "
                "Customize → Connectors → Yours → Reconnect)."),
    "mfa": "Your organisation requires multi-factor authentication for this app. Sign in again in your MCP client and complete it.",
    "no_access": "The signed-in account cannot open it. Ask for access to the workspace (Viewer is enough to plan, Contributor to create), then try again.",
    "not_found": "Check the workspace id and the source name: list_sources shows what the signed-in account can see.",
    "capacity": "The workspace needs an active Fabric capacity (a trial capacity is fine). Assign one, or resume the paused one, and try again.",
    "source_not_ready": "Fabric is still provisioning the SQL analytics endpoint for this source. Wait a minute and try again.",
    "schema_not_found": "list_tables with another schema shows that schema's tables; a lakehouse's default schema is 'dbo' unless it was created with schemas. "
                        "Tables created minutes ago may not be in the SQL analytics endpoint yet: open the endpoint in Fabric and refresh its metadata.",
    "table_not_found": "Check the table name in the SQL analytics endpoint. A table created minutes ago may not be exposed there yet: open the "
                       "endpoint in Fabric and refresh its metadata, then try again.",
    "column_not_found": "Check the column names: the keys you passed must exist in the table.",
    "sql_sign_in": "The SQL analytics endpoint refused the sign-in. Sign in again in your MCP client; if it persists, the account lacks access to the item.",
    "timeout": "Fabric or the SQL endpoint did not answer in time. Try again; a paused capacity or a cold SQL endpoint can cause this.",
    "unreachable": "The server could not reach Fabric. Try again in a moment.",
    "throttled": ("Fabric is rate-limiting requests: the capacity is busy. Wait a little and try again; the Capacity Metrics app "
                  "shows what uses it (https://learn.microsoft.com/fabric/enterprise/metrics-app)."),
    "fabric_unavailable": "Fabric answered with a server error. Try again in a few minutes.",
    "unsupported": "Choose a lakehouse, warehouse, SQL database or mirrored database as the source.",
    "bad_input": "Check the keys and confirmed you passed: table and column names must match list_tables (case does not matter).",
    "server_config": "This is a configuration problem on the connector itself, not with your account. Contact the operator.",
    "feature_disabled": "A Fabric administrator enables this item type in the admin portal's tenant settings; the token's permissions are not the problem.",
    "fabric_refused": "Fabric refused with an error code this server does not know; the answer quotes it. Check the token's permissions, the workspace role and the tenant settings.",
    "already_exists": "An item of that name is already in the workspace and this tool never updates or deletes it. Choose another name, or open the existing item.",
    "fabric_error": "Check the message from Fabric above; list_sources and list_tables show what the account can see.",
    "sql_error": "Check the message from the SQL analytics endpoint above.",
    "unexpected": "Try again. If it keeps failing, report the kind and the message to the operator.",
    "rate_limited": "Wait the number of seconds in retry_after and try again.",
    "upgrade": "This feature is part of the paid plan; the hint names the page with the plans.",
    "capacity_starting": "The demo capacity is starting. Wait the seconds in retry_after and call the same tool again.",
}


def scrub(text: str, limit: int = MAX) -> str:
    """Remove anything that looks like a token or a secret-bearing header, collapse whitespace, cap the length."""
    s = _TOKEN.sub("[token removed]", str(text or ""))
    s = _HEADERISH.sub(r"\1: [removed]", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def _fabric_body(text: str) -> tuple[str, str]:
    """(errorCode, message) from a Fabric error body, or ("", scrubbed text)."""
    try:
        body = json.loads(text or "")
    except ValueError:
        return "", scrub(text)
    if isinstance(body, dict):
        err = body.get("error") if isinstance(body.get("error"), dict) else body
        code = str(err.get("errorCode") or err.get("code") or "")
        msg = str(err.get("message") or err.get("error_description") or "")
        return code, scrub(msg)
    return "", scrub(text)


FIRST_TIME = ("sign_in", "consent", "mfa", "no_access", "capacity", "schema_not_found", "sql_sign_in")   # what a new user meets first


def site_origin() -> str:
    """scheme://host of MCP_PUBLIC_URL (https://krusgraph.com when unset). Parsed, not split on "/mcp": a host such as
    mcp.example.com starts with those letters too."""
    from urllib.parse import urlsplit
    parts = urlsplit(os.environ.get("MCP_PUBLIC_URL", "").strip() or "https://krusgraph.com/mcp")
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else "https://krusgraph.com"


# ONB2: sections that have a page of their own. /docs#<anchor> reaches them only through static/docs.js, so without
# JavaScript (or for a crawler) the reader lands on the overview; the page itself works everywhere.
DOCS_PAGES = {"first-time-errors": "/docs/get-started/first-time-errors"}


def docs_url(anchor: str = "") -> str:
    """The operator's docs page (the origin of MCP_PUBLIC_URL; krusgraph.com when unset): the section's own page when
    it has one (DOCS_PAGES), else /docs with the anchor."""
    if anchor in DOCS_PAGES:
        return f"{site_origin()}{DOCS_PAGES[anchor]}"
    return f"{site_origin()}/docs" + (f"#{anchor}" if anchor else "")


# ONB2: a Conditional Access block is not a multifactor step the user can complete by signing in again. The kind stays
# "mfa" (clients, the editor's EDITOR_HINTS, lineage and missing.py key on it); only the hint differs. Codes from
# Microsoft Learn, "Microsoft Entra authentication and authorization error codes" (entra/identity-platform/
# reference-error-codes, ms.date 3 February 2025, read 24 December 2026): 53000 DeviceNotCompliant, 53001
# DeviceNotDomainJoined, 53002 ApplicationUsedIsNotAnApprovedApp, 53003 BlockedByConditionalAccess, 530032
# BlockedByConditionalAccessOnSecurityPolicy. 50074, 50076 and 50079 are multifactor steps (50076 and 50079 name a
# Conditional Access policy as one possible cause, but what the user does is the multifactor step), so they keep HINTS["mfa"].
MFA_CODES = ("50076", "50079", "50074")
CA_CODES = ("53000", "53001", "53002", "53003", "530032")
CA_HINT = ("Your organisation's Conditional Access policy blocked this sign-in, for example because it requires a "
           "compliant or managed device, an approved app, or does not allow this app. Signing in again does not change "
           "that by itself: ask your Microsoft Entra administrator which Conditional Access policy applies to Krusgraph, "
           "then sign in again in your MCP client.")


def _answer(kind: str, error: str, hint: str | None = None) -> dict:
    hint = hint or HINTS.get(kind, HINTS["unexpected"])
    if kind in FIRST_TIME:
        hint += f" Step by step: {docs_url('first-time-errors')}"
    return {"error": error, "kind": kind, "hint": hint}


# AUTO2: the capacity answer with content. Fabric answers a workspace whose capacity is paused with errorCode
# CapacityNotActive ("Capacity <id> is not active"), and one with no capacity with WorkspaceNotOnCapacity; until AUTO2
# both read "no active capacity: assign one, or resume the paused one", which hid that the workspace IS on a capacity,
# that another capacity may well be active, and who fixes which. Sources (Microsoft Learn, read 14 December 2026):
# - Pause and resume your Fabric capacity (fabric/enterprise/pause-resume): Azure portal → Microsoft Fabric → the
#   capacity → Resume → Yes; "Resuming your capacity also resumes billing"; the Azure RBAC actions read, write,
#   suspend/action and resume/action on the capacity resource.
# - Create workspaces, "Reassign a workspace to a different capacity" (fabric/fundamentals/create-workspaces): workspace
#   settings → Workspace type → Edit → a Fabric type and the capacity; the workspace admin role, the capacity admin or
#   the capacity contributor role.
# - Workspaces - Assign To Capacity (rest/api/fabric/core/workspaces/assign-to-capacity; fabric-rest-api-specs,
#   platform/swagger.json): POST /v1/workspaces/{workspaceId}/assignToCapacity with {"capacityId": <uuid>}, answers
#   202; the caller is admin in the workspace and contributor or admin on the capacity; delegated scopes
#   Capacity.ReadWrite.All and Workspace.ReadWrite.All, which this app never asks for (access.py), so the call is
#   one for a person to copy and send with their own sign-in, never one Krusgraph sends.
# - Capacities - List Capacities (rest/api/fabric/core/capacities/list-capacities): GET /v1/capacities, each with
#   state Active or Inactive, for the person who looks for an active one.
# AUTO3: the one click path for putting a workspace on a capacity, for every answer, page and step that names it.
# Learn, Create workspaces, "Reassign a workspace to a different capacity" (ms.date 30 January 2026, read 14 December
# 2026): "Open the workspace settings and choose Workspace type. Information about the current workspace type is
# displayed. Select Edit." AUTO4: that is the only path named; the older name for the setting is no longer given.
WORKSPACE_TYPE_STEPS = ("Workspace settings", "Workspace type", "Edit")
WORKSPACE_TYPE_PATH = " → ".join(WORKSPACE_TYPE_STEPS)
LEARN_PAUSE_RESUME = "https://learn.microsoft.com/fabric/enterprise/pause-resume"
LEARN_REASSIGN = "https://learn.microsoft.com/fabric/fundamentals/create-workspaces#reassign-a-workspace-to-a-different-capacity"
LEARN_ASSIGN_CALL = "https://learn.microsoft.com/rest/api/fabric/core/workspaces/assign-to-capacity"
LEARN_LIST_CAPACITIES = "https://learn.microsoft.com/rest/api/fabric/core/capacities/list-capacities"
LEARN_TRIAL = "https://learn.microsoft.com/fabric/fundamentals/fabric-trial"
FABRIC_API = "https://api.fabric.microsoft.com"
_GUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_NOT_ASSIGNED = re.compile(r"notoncapacity|not assigned|no capacity|not on (?:a |an |any )?capacity", re.I)
_NOT_ACTIVE = re.compile(r"capacitynotactive|notactive|not active|inactive|paus|suspend", re.I)


def capacity_case(code: str = "", msg: str = "") -> str:
    """not_active (the workspace is on a capacity that is paused or inactive), no_capacity (on none), or unknown."""
    if code == "CapacityNotActive":
        return "not_active"
    if code == "WorkspaceNotOnCapacity":
        return "no_capacity"
    blob = f"{code} {msg}"
    if _NOT_ASSIGNED.search(blob):
        return "no_capacity"
    if _NOT_ACTIVE.search(blob):
        return "not_active"
    return "unknown"


def _workspace_guid(where: str) -> str:
    """The workspace's id when the call named it by id (where_from: "workspace '<id>', ..."), else ""."""
    m = re.search(r"workspace '([^']*)'", where or "")
    return m.group(1) if m and _GUID.fullmatch(m.group(1)) else ""


def capacity_fixes(case: str, workspace_id: str = "") -> list[dict]:
    """The fixes for a capacity answer, each with who does it, the click path, the Learn link and, where Learn
    documents a call, the call to copy (method, url, body; never a token: the person sends it with their own sign-in)."""
    wid = workspace_id or "{workspaceId}"
    resume = {"fix": "Resume the capacity the workspace is on",
              "who": "An administrator of that capacity in Azure (the resume/action right on the capacity resource)",
              "click_path": "Azure portal → Microsoft Fabric → the capacity → Resume → Yes",
              "learn": LEARN_PAUSE_RESUME, "note": "Resuming also resumes billing."}
    assign = {"fix": "Assign the workspace to a capacity that is active",
              "who": "A workspace admin who is also admin or contributor on the active capacity",
              "click_path": f"Fabric → the workspace → {WORKSPACE_TYPE_PATH} → a Fabric type and the active capacity",
              "learn": LEARN_REASSIGN,
              "call": {"method": "POST", "url": f"{FABRIC_API}/v1/workspaces/{wid}/assignToCapacity",
                       "body": {"capacityId": "<the id of an active capacity>"},
                       "find_capacity": f"GET {FABRIC_API}/v1/capacities lists the capacities you can use, each with "
                                        "state Active or Inactive",
                       "scopes": "Capacity.ReadWrite.All and Workspace.ReadWrite.All",
                       "learn": LEARN_ASSIGN_CALL, "learn_list": LEARN_LIST_CAPACITIES,
                       "note": "Sent by that person with their own sign-in. Krusgraph does not send it and does not ask "
                               "for these permissions."},
              "note": "Fabric items do not move across regions: choose a capacity in the workspace's region."}
    if case == "no_capacity":
        return [assign, {"fix": "No capacity at all: start a Fabric trial", "who": "Any user the tenant allows",
                         "click_path": "Fabric → your photo, upper right (Account manager) → Start trial", "learn": LEARN_TRIAL,
                         "note": "If Start trial is not there, trials may be off in your tenant."}]
    return [resume, assign]


def capacity_answer(code: str = "", msg: str = "", where: str = "the request") -> dict:
    """kind capacity, with the case, what it means, the fixes and who does each (AUTO2)."""
    case = capacity_case(code, msg)
    quoted = ". ".join(x.rstrip(".") for x in (code, msg) if x)
    said = f" Fabric said: {quoted}." if quoted else ""
    if case == "not_active":
        error = ("The workspace is assigned to a Fabric capacity that is not active (paused or suspended). Another "
                 "capacity in your organisation may well be active: the workspace stays on this one until someone "
                 f"resumes it or moves the workspace.{said}")
        hint = ("Two fixes: resume that capacity (its administrator, in the Azure portal; this restarts its billing), or "
                "assign the workspace to a capacity that is active (a workspace admin who is also admin or contributor on "
                f"that capacity: {WORKSPACE_TYPE_PATH}, or the call in fixes). A trial capacity is "
                "fine. Krusgraph never resumes or assigns a capacity for you.")
    elif case == "no_capacity":
        error = f"The workspace is not assigned to any Fabric capacity, so nothing can run in it.{said}"
        hint = ("Assign the workspace to an active capacity (a workspace admin who is also admin or contributor on that "
                f"capacity: {WORKSPACE_TYPE_PATH}, or the call in fixes); a trial capacity is fine. "
                "Krusgraph never assigns a capacity for you.")
    else:
        error = f"The workspace has no active Fabric capacity.{said}"
        hint = HINTS["capacity"]
    out = _answer("capacity", error)
    if hint != HINTS["capacity"]:
        out["hint"] = hint + out["hint"][len(HINTS["capacity"]):]
    out["capacity_case"] = case
    out["fixes"] = capacity_fixes(case, _workspace_guid(where))
    return out


def classify_http(status: int, body_text: str = "", where: str = "the request") -> dict:
    """A Fabric REST status (and body) → answer."""
    code, msg = _fabric_body(body_text)
    blob = f"{code} {msg}".lower()
    if status == 401:
        return _answer("sign_in", f"Fabric did not accept the sign-in for {where} (HTTP 401).")
    if re.search(r"capacity", blob) and re.search(r"paus|not active|inactive|suspend|not assigned|no capacity|not on|unavailable|notoncapacity|notactive", blob):
        return capacity_answer(code, msg, where)
    if status == 429 or "throttl" in blob:              # n197: PFE_FABRIC_THROTTLED (seen live 10 November 2026) is throttling too
        return _answer("throttled", f"Fabric is throttling {where} (HTTP {status}{(': ' + (code or msg)) if (code or msg) else ''}).")
    if status == 403:
        return _answer("no_access", f"The signed-in account has no access to {where} (HTTP 403{(': ' + msg) if msg else ''}).")
    if status == 404:
        return _answer("not_found", f"{where[0].upper() + where[1:]} was not found (HTTP 404{(': ' + msg) if msg else ''}).")
    if status == 429:
        return _answer("throttled", f"Fabric is throttling {where} (HTTP 429).")
    if status >= 500:
        return _answer("fabric_unavailable", f"Fabric answered HTTP {status} for {where}{(': ' + msg) if msg else ''}.")
    return _answer("fabric_error", f"Fabric answered HTTP {status} for {where}{(': ' + (msg or code)) if (msg or code) else ''}.")


def _aadsts(text: str) -> dict | None:
    """Entra error codes that mean something specific to the user."""
    m = re.search(r"AADSTS(\d+)", text)
    code = m.group(1) if m else ""
    low = text.lower()
    if code == "65001" or "consent" in low:
        from .approval import words                     # CONSENT1: the approval link and the text for the administrator
        error, hint, more = words(code)
        return {"error": error, "kind": "consent", "hint": hint, **more}
    if code in CA_CODES or (code not in MFA_CODES and "conditional access" in low and "multi-factor" not in low):
        return _answer("mfa", f"Your organisation's Conditional Access policy blocked the token exchange (Entra AADSTS{code}).",
                       hint=CA_HINT)
    if code in MFA_CODES or "multi-factor" in low or "conditional access" in low:
        return _answer("mfa", f"Your organisation's sign-in policy blocked the token exchange (Entra AADSTS{code}).")
    if code in ("7000215", "7000222", "700016", "90002", "700025"):
        return _answer("server_config", f"The connector's own Entra registration was rejected (AADSTS{code}).")
    if code in ("50058", "50173", "70008", "700082", "500133", "50013", "50027"):
        return _answer("sign_in", f"The sign-in has expired or was revoked (Entra AADSTS{code}).")
    return None


def _sql(exc: Exception, where: str) -> dict | None:
    """pyodbc-style errors, by message, so the mapping does not need the driver installed."""
    text = scrub(str(exc))
    low = text.lower()
    name = type(exc).__name__
    sqlish = type(exc).__module__.startswith("pyodbc") or name in ("OperationalError", "ProgrammingError", "InterfaceError", "DatabaseError", "DataError")
    if not sqlish and not re.search(r"\[(?:SQL Server|ODBC)", text) and "hyt00" not in low:
        return None
    if "invalid object name" in low or "42s02" in low:
        return _answer("table_not_found", f"The SQL analytics endpoint has no such table for {where}: {text}")
    if "invalid column name" in low or "42s22" in low:
        return _answer("column_not_found", f"The SQL analytics endpoint has no such column for {where}: {text}")
    if "login failed" in low or "18456" in low or "28000" in low:
        return _answer("sql_sign_in", f"The SQL analytics endpoint refused the sign-in for {where}.")
    if "timeout" in low or "hyt00" in low or "hyt01" in low:
        return _answer("timeout", f"The SQL analytics endpoint timed out for {where}.")
    if "cannot open database" in low or "4060" in low or "cannot open server" in low:
        return _answer("not_found", f"The SQL analytics endpoint has no such database for {where}: {text}")
    if "08001" in low or "08s01" in low or "could not open a connection" in low or "unable to connect" in low:
        return _answer("unreachable", f"The server could not reach the SQL analytics endpoint for {where}.")
    return _answer("sql_error", f"The SQL analytics endpoint answered with an error for {where}: {text}")


# n172: which SQL errors are transient, so that a read is tried again on a fresh connection (platforms/fabric.py,
# connect). Seen live on 8 November 2026: plan_backend's R5 counting query failed with "TCP Provider: Error code 0x2714"
# and the plan silently had one link fewer than validate_plan a moment later. Sources:
# - Microsoft Learn, "Troubleshoot common connection issues to Azure SQL Database and SQL database in Fabric"
#   (azure-sql/database/troubleshoot-common-errors-issues, updated 19 October 2026, read 8 November 2026), "List of
#   transient fault error codes": 615, 926, 4221, 40197, 40501, 40613, 49918, 49919, 49920; and "A connection was
#   successfully established... (provider: TCP Provider, error: 0 - An existing connection was forcibly closed by the
#   remote host)" / "A transport-level error has occurred": "applications should use a fixed number of retry attempts
#   for these errors before considering them permanent failures". Its "Implement retry logic" recommends 5 s before the
#   first retry, growing exponentially (RETRY_DELAYS below is shorter: one counting query inside a chat's tool call).
# - The ODBC SQLSTATE 08S01 ("Communication link failure", ODBC Appendix A: ODBC Error Codes), which ODBC Driver 18
#   raises with the TCP Provider's socket error: 0x2714 (10004, WSAEINTR, the case seen live), 0x2746 (10054,
#   connection reset), 0x2745 (10053, aborted), 0x68 (104, ECONNRESET on Linux), 0x20 (32, broken pipe).
# - This module's own mapping (_sql above): 08S01 and a dropped connection are "unreachable"; the sign-in (28000,
#   18456), a missing object or column (42S02, 42S22), a syntax or permission error (42000) and a timeout (HYT00,
#   HYT01) are not transient here and are never tried again: a second try gives the same answer, or doubles the wait.
TRANSIENT_SQL_NUMBERS = ("615", "926", "4221", "40197", "40501", "40613", "49918", "49919", "49920")
TRANSIENT_TCP_CODES = ("0x2714", "0x2746", "0x2745", "0x68", "0x20")
_NOT_TRANSIENT = re.compile(r"28000|18456|login failed|42000|42s02|42s22|invalid object name|invalid column name|"
                            r"incorrect syntax|permission|hyt00|hyt01|timeout expired|aadsts", re.I)
_TRANSIENT = re.compile(r"08s01|communication link failure|transport-level error|forcibly closed|connection reset|"
                        r"tcp provider: error code (?:" + "|".join(TRANSIENT_TCP_CODES) + r")\b|"
                        r"(?:\(|\[|error |code |^)(?:" + "|".join(TRANSIENT_SQL_NUMBERS) + r")(?:\)|\]|[\s:;,.]|$)", re.I)


def transient(exc: BaseException) -> bool:
    """True for a SQL error worth one more try on a fresh connection (the list above); False for everything else,
    above all the sign-in and syntax errors, which never are."""
    text = str(exc)
    if not text or _NOT_TRANSIENT.search(text):
        return False
    return bool(_TRANSIENT.search(text))


class SchemaEmpty(LookupError):
    """INFORMATION_SCHEMA returned no tables: the schema does not exist in this source (or has no tables)."""


class PlatformError(Exception):
    """A platform adapter's own failure, already in the user's words (fabric_backend/platforms/): the adapter knows its
    platform's errors and next steps, so it brings the kind and the hint; explain() only scrubs the text."""

    def __init__(self, kind: str, error: str, hint: str):
        super().__init__(error)
        self.kind, self.error, self.hint = kind, error, hint


class TimeLimit(TimeoutError):
    """n218: a tool's own time limit was reached before this read started (plan_drift): said as such, never retried."""


def explain(exc: BaseException, where: str = "the request") -> dict:
    """Any exception from a tool → the answer the user sees. Never includes headers, tokens or a traceback."""
    try:
        import requests
        req_exc: tuple = (requests.exceptions.RequestException,)
        timeout_exc: tuple = (requests.exceptions.Timeout,)
        conn_exc: tuple = (requests.exceptions.ConnectionError,)
        http_exc: tuple = (requests.exceptions.HTTPError,)
    except ImportError:  # pragma: no cover
        req_exc = timeout_exc = conn_exc = http_exc = ()
    text = scrub(str(exc))
    low = text.lower()
    if type(exc).__name__ == "TimeUp":                                  # n226: the call's one time budget (budget.py)
        return {"error": text, "kind": "time_limit",
                "hint": "Nothing more was read after the budget ran out. Narrow the call (tables=[...], a schema with fewer "
                        "tables) or call again; a check (validate_plan) returns what it counted and a resume_from instead."}
    if isinstance(exc, TimeLimit):
        return {"error": text, "kind": "time_limit", "hint": "Not read: the tool's time limit was reached first."}
    if isinstance(exc, SchemaEmpty):
        return _answer("schema_not_found", text)
    if isinstance(exc, PlatformError):
        return {"error": scrub(exc.error), "kind": exc.kind, "hint": scrub(exc.hint, 600)}
    if type(exc).__name__ in ("PlanInputError", "LayerSchemaError"):
        out = _answer("bad_input", text)
        if low.startswith("tables:") and "not in the schema" not in low:  # WB2 (#55): a table in the wrong role, not keys
            out["hint"] = ("Check tables=: name tables of the plan, in the role the tool needs (analyze_schema shows each "
                           "table's role, for example which are fact tables). Leave tables out to use them all.")
        elif " is not ready on this data" in low:                       # AP3: the data, not the keys
            out["hint"] = ("The data does not support this analysis yet; the error names what is missing. analysis_plan "
                           "ranks the analyses and lists in land_next what to land; draft a notebook for one it calls ready "
                           "or partial.")
        elif low.startswith(("silver_schema", "gold_schema")):          # WB2 (#54)
            out["hint"] = ("Check silver_schema and gold_schema: a lakehouse schema name (letters, digits, underscores), "
                           "or leave them out to use the pipeline's, else silver and gold.")
        return out
    if type(exc).__name__ == "SchemaAmbiguous":                       # n175: two schemas that differ only by case
        return {"error": text, "kind": "schema_ambiguous", "schemas": list(getattr(exc, "names", [])),
                "hint": "Ask the user which schema they mean, then call again with schema spelled exactly as one of these. "
                        "Nothing was read from the tables or changed."}
    if type(exc).__name__ == "ReviewFileError":
        return {"error": text, "kind": "bad_input",
                "hint": "Pass the review file back as review_plan wrote it (the JSON object or its text), and name items in "
                        "decisions by the ids in its items list, such as key:orders or rel:orders.customer_id>customers."}
    if isinstance(exc, PermissionError):
        return _answer("sign_in", "No signed-in user on this request.")
    if type(exc).__name__ == "KeyVaultError":
        return _answer("server_config", f"The connector could not read its own sign-in secret from Azure Key Vault: {text}")
    if type(exc).__name__ == "TokenError":
        hit = _aadsts(text)
        if hit:
            return hit
        if "on-behalf-of" in low:
            return _answer("sign_in", f"The sign-in could not be exchanged for a Fabric token: {text}")
        return _answer("sign_in", "The sign-in on this request is not valid any more.")
    if isinstance(exc, timeout_exc) or isinstance(exc, (socket.timeout, TimeoutError)):
        return _answer("timeout", f"Fabric did not answer in time for {where}.")
    if isinstance(exc, http_exc):
        resp = getattr(exc, "response", None)
        status = getattr(resp, "status_code", 0) or 0
        body = getattr(resp, "text", "") or ""
        return classify_http(int(status), body, where)
    if isinstance(exc, conn_exc):
        return _answer("unreachable", f"The server could not reach Fabric for {where}.")
    if isinstance(exc, req_exc):
        return _answer("unreachable", f"The request to Fabric failed for {where}: {type(exc).__name__}.")
    if isinstance(exc, ImportError) and "pyodbc" in low:
        return _answer("server_config", "The SQL driver is not installed on this server.")
    sql = _sql(exc, where)
    if sql:
        return sql
    if isinstance(exc, RuntimeError):
        if "no sql" in low or "sql analytics endpoint yet" in low or "no sql endpoint" in low:
            return _answer("source_not_ready", text)
        if "no bearer token" in low or "no fabric_tenant_id" in low:
            return _answer("server_config", "The connector has no sign-in and no service principal configured.")
        if "fabric_odbc" in low:
            return _answer("server_config", text)
        return _answer("fabric_error", text)
    if isinstance(exc, KeyError):                                     # ERRFIX1: before LookupError, its base class
        return _answer("fabric_error", f"Fabric's answer for {where} was missing {text}.")
    if isinstance(exc, LookupError):
        return _answer("not_found", text)
    if isinstance(exc, ValueError) and "cannot expose item type" in low:
        return _answer("unsupported", text)
    return _answer("unexpected", f"{type(exc).__name__} while handling {where}: {text}" if text else f"{type(exc).__name__} while handling {where}.")


def where_from(fn, args, kwargs) -> str:
    """'workspace X, source Y, schema Z' from the tool's own arguments, for the messages."""
    try:
        bound = inspect.signature(fn).bind_partial(*args, **kwargs).arguments
    except TypeError:
        bound = dict(kwargs)
    parts = [f"{k} {bound[k]!r}" for k in ("workspace", "source", "api", "schema", "name") if bound.get(k) not in (None, "")]
    return ", ".join(parts) if parts else "the request"


# n175: the schema name a call typed and the name the metadata returned, when they differ only by case ("Shop" typed,
# "shop" in the lakehouse). The reader sets it; safe() adds it to the tool's JSON answer as schema_used.
SCHEMA_USED: contextvars.ContextVar = contextvars.ContextVar("krusgraph_schema_used", default=None)


def note_schema(asked: str | None, used: str) -> None:
    """Record that `asked` was read as `used` (a no-op when they are the same)."""
    if asked and asked != used:
        from .multi_schema import empty_parts, is_multi, schema_words
        empty = empty_parts(asked, used)
        if empty:                                   # MS1: "sap+crm" with crm empty is read as the schema sap alone
            gone = schema_words("+".join(empty)).split(" ", 1)[1]
            SCHEMA_USED.set({"asked": asked, "used": used, "empty": empty,
                             "note": f"{schema_words(asked)[0].upper()}{schema_words(asked)[1:]} were asked for; {gone} "
                                     f"{'has' if len(empty) == 1 else 'have'} no tables, so "
                                     + (f"the plan combines the {schema_words(used)}." if is_multi(used) else
                                        f"the plan reads the {schema_words(used)} alone, its tables named as a one-schema "
                                        "read names them.")})
            return
        SCHEMA_USED.set({"asked": asked, "used": used,
                         "note": f"Schema {asked!r} was read as {used!r}, the name the source's metadata returns; every query "
                                 f"used {used!r}."})


def with_schema_used(text):
    """The answer with schema_used when the call's schema was read under another case; other answers unchanged."""
    used = SCHEMA_USED.get()
    if not used or not isinstance(text, str) or not text.lstrip().startswith("{"):
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if not isinstance(data, dict) or "schema_used" in data:
        return text
    return json.dumps({"schema_used": used, **data}, indent=2, default=str)


def _bounded_call(fn, sig, args, kwargs) -> bool:
    """n226: whether this call runs under the time budget: every call but a creating one (dry_run false)."""
    if sig is None or "dry_run" not in sig.parameters:
        return True
    default = sig.parameters["dry_run"].default
    try:
        dry = sig.bind_partial(*args, **kwargs).arguments.get("dry_run", default)
    except TypeError:
        dry = default
    return bool(dry) if dry is not inspect.Parameter.empty else True


def _surge(text):
    """IGF1 (ignite.py, item 3): a capacity or throttled answer names workspace-level surge protection when
    KRUSGRAPH_IGNITE is on; unchanged otherwise."""
    from .ignite import with_surge
    return with_surge(text)


def safe(fn):
    """Decorator for MCP tools: exceptions become the JSON answer; the signature stays intact for the schema.
    n226: the call runs under one time budget (budget.py; not a creating call), and an answer made from a plan gets
    `coverage` (coverage.py), both here so that every tool has them."""
    from . import budget, coverage, refused_names
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        sig = None

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        token = SCHEMA_USED.set(None)
        noted = coverage.begin()
        names = refused_names.begin()                                      # HARDEN1: names a read of this call left out
        try:
            with budget.call(bounded=_bounded_call(fn, sig, args, kwargs)):
                return _surge(coverage.with_coverage(refused_names.with_left_out(with_schema_used(fn(*args, **kwargs))), fn.__name__))
        except Exception as exc:  # noqa: BLE001 — every failure gets the same treatment: explained, never leaked
            answer = explain(exc, where_from(fn, args, kwargs))
            if refused_names.noted():
                answer["names_left_out"] = refused_names.noted()
            if os.environ.get("KRUSGRAPH_DEBUG_ERRORS"):
                answer["debug"] = f"{type(exc).__module__}.{type(exc).__name__}"
            return _surge(json.dumps(answer, indent=2))
        finally:
            refused_names.end(names)
            coverage.end(noted)
            SCHEMA_USED.reset(token)
    return wrapper
