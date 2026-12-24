"""VL6 (15 December 2026, experimental): the agent pane in /app's chat column, POST /app/api/agent.

    POST /app/api/agent {action: "agents"}                     the Fabric data agents in the workspace this session
                                                               chose in the guided path: [{id, name}], or none
                                                               APFEAT1: with `suggest`, questions built by fixed
                                                               rules from the plan's names (suggestions); the pane
                                                               only puts one in the box, the person sends it
    POST /app/api/agent {action: "ask", agent, question}       one question to one of those data agents, answered by
                                                               the data agent itself, with the person's own sign-in

Off by default. The route is the site's ordinary 404 for every method unless KRUSGRAPH_AGENT_PANE is 1, true, yes or on
(read on every request) AND /app itself is open. With the switch on it sits behind exactly AP1's locks (this site's
Origin and JSON only, a session of an allow-listed tenant, a rate limit per session, no-store and noindex).

Krusgraph hosts no model and sends nothing to any other AI service. The answer is the Fabric data agent's own: the
question goes to the data agent's endpoint in Fabric with a token from the on-behalf-of exchange of the person's own
sign-in (guided_app.SessionTokens.fabric, the https://api.fabric.microsoft.com/.default scope), and the answer's text
comes back as the data agent gave it. Nothing is kept: not the question, not the answer, not in a log line.

The pane only asks and reads. It never creates, changes or deletes an item: the live client (FabricAgentClient) can
send exactly three requests, and refuses any other before it leaves this process (`allowed`):
- GET  https://api.fabric.microsoft.com/v1/workspaces                    (a workspace's id from its name)
- GET  https://api.fabric.microsoft.com/v1/workspaces/{id}/items?type=DataAgent   (the data agents; read)
- POST https://api.fabric.microsoft.com/v1/mcp/workspaces/{id}/dataagents/{id}/agent with the MCP methods initialize,
  notifications/initialized, tools/list and tools/call only (the data agent's one tool: a question, an answer)
Creating a data agent stays in the guided path: create_data_agent, through AP2's dry run, confirm and Create.

What Microsoft documents (Learn, "Data agent as Model Context Protocol server", updated 4 September 2026,
https://learn.microsoft.com/en-us/fabric/data-science/data-agent-mcp-server): a published data agent is an MCP server
with a single tool at https://api.fabric.microsoft.com/v1/mcp/workspaces/{WorkspaceId}/dataagents/{DataAgentId}/agent,
over streamable HTTP; a bearer token "for the https://api.fabric.microsoft.com/.default scope", a user or a service
principal; the flow is initialize, tools/list, tools/call; the answer is the text blocks of the tool's result; the URL
"works only after you publish the data agent". To confirm (not in the docs, not tried live by us): which delegated
permission of the Fabric API the endpoint checks in a token from an on-behalf-of exchange, the tool's name and argument
(read from tools/list, never assumed), and the error bodies for an unpublished agent or a missing permission. Until it
has been tried live the pane is experimental, and so is every sentence about it.
"""
from __future__ import annotations

from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

import json
import os
import re

ENV = "KRUSGRAPH_AGENT_PANE"
ON = ("1", "true", "yes", "on")
ACTIONS = ("agents", "ask")
MAX_QUESTION = 1000                      # characters; the request body is at most guided_app.MAX_BODY
FABRIC = "https://api.fabric.microsoft.com"
SCOPE = "https://api.fabric.microsoft.com/.default"
DOC = "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-mcp-server"
MCP_METHODS = ("initialize", "notifications/initialized", "tools/list", "tools/call")
PROTOCOL = "2025-06-18"
TIMEOUT = 90                             # seconds for one answer; a question over large tables can take a while
_GUID = r"[0-9a-fA-F-]{36}"
ALLOWED = (("get", re.compile(rf"^{re.escape(FABRIC)}/v1/workspaces(\?continuationToken=[^&#]+)?$")),
           ("get", re.compile(rf"^{re.escape(FABRIC)}/v1/workspaces/{_GUID}/items\?type=DataAgent(&continuationToken=[^&#]+)?$")),
           ("post", re.compile(rf"^{re.escape(FABRIC)}/v1/mcp/workspaces/{_GUID}/dataagents/{_GUID}/agent$")))


def on() -> bool:
    """KRUSGRAPH_AGENT_PANE, read on every request; off unless 1, true, yes or on."""
    return os.environ.get(ENV, "").strip().lower() in ON


def allowed(method: str, url: str) -> bool:
    """The requests the pane may send, and no others: two reads and the data agent's MCP endpoint."""
    return any(method == m and rx.match(url) for m, rx in ALLOWED)


class Refused(Exception):
    """A request the pane may not send (never reached the network)."""


class AgentError(Exception):
    def __init__(self, kind: str, error: str, hint: str = "") -> None:
        super().__init__(error)
        self.kind, self.error, self.hint = kind, error, hint


# ------------------------------------------------------------------ the interface -----------------------------------

class AgentClient:
    """What the pane needs from Fabric. The live client is FabricAgentClient; the tests give a fake."""

    def workspace_id(self, workspace: str) -> str:          # an id, or a name the person can see
        raise NotImplementedError

    def list_agents(self, workspace_id: str) -> list[dict]:  # [{id, name}]
        raise NotImplementedError

    def ask(self, workspace_id: str, agent_id: str, question: str) -> dict:   # {answer, tool}
        raise NotImplementedError


class FabricAgentClient(AgentClient):
    """Experimental: the documented MCP endpoint of a published data agent, called with the person's own token. `http`
    is requests (or a test double with the same get/post); every request passes `allowed` first."""

    def __init__(self, token, http=None) -> None:
        self._token, self._http = token, http

    def _send(self, method: str, url: str, headers: dict | None = None, body: dict | None = None):
        if not allowed(method, url):
            raise Refused(f"{method.upper()} {url.split('?')[0]}")
        if method == "post" and (body or {}).get("method") not in MCP_METHODS:
            raise Refused(f"MCP method {(body or {}).get('method')!r}")
        http = self._http
        if http is None:
            import requests as http
        h = {"Authorization": f"Bearer {self._token()}", **(headers or {})}
        if method == "get":
            return http.get(url, headers=h, timeout=30)
        return http.post(url, headers=h, data=json.dumps(body), timeout=TIMEOUT)

    def _pages(self, url: str) -> list[dict]:
        out = []
        while url:
            r = self._send("get", url)
            _raise_for(r)
            body = r.json()
            out += body.get("value") or []
            url = _next_page(body, url)         # Fabric's next page; it passes `allowed` like the first
        return out

    def workspace_id(self, workspace: str) -> str:
        if re.fullmatch(_GUID, workspace or ""):
            return workspace.lower()
        for w in self._pages(f"{FABRIC}/v1/workspaces"):
            if str(w.get("displayName") or "").lower() == str(workspace).lower():
                return str(w["id"]).lower()
        raise AgentError("not_found", "That workspace is not one this sign-in can see.")

    def list_agents(self, workspace_id: str) -> list[dict]:
        rows = self._pages(f"{FABRIC}/v1/workspaces/{workspace_id}/items?type=DataAgent")
        return sorted(({"id": str(r["id"]), "name": str(r.get("displayName") or "")} for r in rows
                       if r.get("type", "DataAgent") == "DataAgent" and r.get("id")), key=lambda a: a["name"].lower())

    def ask(self, workspace_id: str, agent_id: str, question: str) -> dict:
        url = f"{FABRIC}/v1/mcp/workspaces/{workspace_id}/dataagents/{agent_id}/agent"
        base = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        r = self._send("post", url, base, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                           "params": {"protocolVersion": PROTOCOL, "capabilities": {},
                                                      "clientInfo": {"name": "krusgraph-app", "version": "1"}}})
        _raise_for(r)
        init = _rpc(r)
        h = {**base, "MCP-Protocol-Version": str((init.get("result") or {}).get("protocolVersion") or PROTOCOL)}
        sid = (getattr(r, "headers", None) or {}).get("Mcp-Session-Id")
        if sid:
            h["Mcp-Session-Id"] = sid
        _raise_for(self._send("post", url, h, {"jsonrpc": "2.0", "method": "notifications/initialized"}))
        r = self._send("post", url, h, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        _raise_for(r)
        tools = ((_rpc(r).get("result") or {}).get("tools")) or []
        if not tools:
            raise AgentError("not_found", "The data agent offered no tool to ask.",
                             "A data agent answers only after it is published (Settings, Publishing, in Fabric).")
        tool = tools[0]
        props = list(((tool.get("inputSchema") or {}).get("properties") or {}).keys())
        if not props:
            raise AgentError("error", "The data agent's tool takes no question.")
        r = self._send("post", url, h, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                        "params": {"name": tool.get("name"), "arguments": {props[0]: question}}})
        _raise_for(r)
        got = _rpc(r)
        if got.get("error"):
            raise AgentError("error", "The data agent did not answer: " + str((got["error"] or {}).get("message") or "")[:300])
        res = got.get("result") or {}
        text = "\n".join(str(b.get("text") or "") for b in res.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
        if res.get("isError"):
            raise AgentError("error", "The data agent answered with an error: " + text[:300])
        return {"answer": text, "tool": str(tool.get("name") or "")}


def _rpc(r) -> dict:
    """A JSON-RPC answer: a JSON body, or the last `data:` event of a text/event-stream body (streamable HTTP)."""
    ctype = str((getattr(r, "headers", None) or {}).get("Content-Type") or (getattr(r, "headers", None) or {}).get("content-type") or "")
    text = r.text if hasattr(r, "text") else ""
    if "text/event-stream" in ctype:
        last = None
        for line in text.splitlines():
            if line.startswith("data:"):
                try:
                    msg = json.loads(line[5:].strip())
                except ValueError:
                    continue
                if isinstance(msg, dict) and ("result" in msg or "error" in msg):
                    last = msg
        return last or {}
    try:
        got = json.loads(text) if text else {}
    except ValueError:
        got = {}
    return got if isinstance(got, dict) else {}


def _raise_for(r) -> None:
    status = int(getattr(r, "status_code", 200))
    if status < 400:
        return
    body = (getattr(r, "text", "") or "")[:2000].lower()
    if status == 401 or "consent" in body or "scope" in body or "insufficient" in body:
        raise AgentError("consent", "Fabric did not accept your sign-in for the data agent (a permission is missing).",
                         "An administrator of your Entra organisation grants Krusgraph's app the Fabric permission once; "
                         "then sign in again. Which permission the data agent's endpoint needs is to be confirmed.")
    if status == 403:
        raise AgentError("no_access", "You have no access to that data agent or its data.",
                         "The data agent's owner shares it with you, and you need read access to its data sources.")
    if status == 404:
        raise AgentError("not_found", "Fabric did not find that data agent's endpoint.",
                         "A data agent answers only after it is published (Settings, Publishing, in Fabric).")
    if status == 429:
        raise AgentError("rate_limited", "Fabric asked to wait before the next question.")
    raise AgentError("error", f"Fabric answered {status}.")


# ------------------------------------------------------------------ what the endpoint does --------------------------

def client_for(tokens) -> AgentClient:
    """The live client, with the session's own on-behalf-of token (tests replace this function with a fake)."""
    return FabricAgentClient(tokens.fabric)


_CHOSEN = None                           # per session: the workspace the guided path chose last (only while on)


def _chosen():
    global _CHOSEN
    if _CHOSEN is None:
        from .guided_app import MAX_SESSIONS, Store
        _CHOSEN = Store(MAX_SESSIONS)
    return _CHOSEN


def saw_step(sid: str, out) -> None:
    """Called after each guided step: keeps the workspace the step chose, for the pane. A no-op with the switch off."""
    if not on() or not sid or not isinstance(out, dict) or out.get("error"):
        return
    ws = (out.get("chosen") or {}).get("workspace")
    if isinstance(ws, str) and ws and "+" not in ws:
        from .guided_app import SESSION_TTL
        import time
        _chosen().put(sid, {"workspace": ws[:256]}, time.time() + SESSION_TTL)


def _workspace(sid: str, who: str) -> str | None:
    """The workspace of the data product the session holds (a Check or a dry run), else the one the guided path chose."""
    from .guided_studio import held
    c = held(sid, who).get("c") or {}
    if c.get("workspace"):
        return str(c["workspace"])
    return (_chosen().get(sid) or {}).get("workspace") or None


def agents(client: AgentClient, sid: str, who: str) -> dict:
    ws = _workspace(sid, who)
    if not ws:
        return {"agents": [], "workspace": None, "kind": "choose_data",
                "say": "Choose a workspace in the guided path first: the pane asks the data agents in that workspace."}
    found = client.list_agents(client.workspace_id(ws))
    if not found:
        return {"agents": [], "workspace": ws, "kind": "no_agent",
                "say": f"There is no data agent in {ws} yet. The guided path's dry run shows the data agent Krusgraph "
                       "would create (create_data_agent) and writes nothing; Create writes it after your confirm."}
    out = {"agents": found, "workspace": ws}
    try:
        got = suggestions(sid, who)
    except Exception:                    # a suggestion is a convenience: the list of data agents stands without it
        got = []
    if got:
        out["suggest"] = got
    return out


MAX_SUGGEST = 4                          # APFEAT1: at most four suggested questions


def suggestions(sid: str, who: str) -> list[dict]:
    """APFEAT1: questions the person could ask the data agent, built by fixed rules from the names in the plan this
    session holds (a Check or a dry run, guided_studio.held): the measures the semantic model draft suggests
    (studio_state.measures) and the links the rows hold (studio_state.graph). A suggestion is a question only: the pane
    puts it in the box and the person sends it; the answer is the data agent's own. No model, no row is read, nothing
    is invented: every name comes from the plan. Empty when the session holds no plan.

    The rules, in order, at most MAX_SUGGEST:
      count  "How many rows are in T?"        T: the table of the first row-count measure (a fact table in the plan)
      total  "What is M in T?"                M: each of the first two sum measures, T its table
      by     "What is M in T by D?"           M, T: the first sum measure whose table has a link to a dimension table D
                                              that the rows hold (check passed, no decision open), D the first by name"""
    from .guided_studio import held
    h = held(sid, who)
    if h.get("error") or h.get("review") is None:
        return []
    from . import studio_state as ss
    from .review import read as read_review
    rv = read_review(h["review"])
    plan = ss.plan_of_review(rv)
    ms = [m for m in ss.measures(plan, rv)["suggested"] if m.get("table") and m.get("name")]
    g = ss.graph(plan, rv)
    dims = {n["name"] for n in g["nodes"] if n.get("type") == "table" and n.get("role") == "dimension"}
    held_links: dict[str, set] = {}
    for e in g["edges"]:
        if e.get("type") == "relationship" and e.get("check") == "passed" and not e.get("open"):
            src, dst = str(e["from"]).removeprefix("table:"), str(e["to"]).removeprefix("table:")
            if dst in dims:
                held_links.setdefault(src, set()).add(dst)
    counts = [m for m in ms if str(m.get("expression", "")).startswith("COUNTROWS(")]
    sums = [m for m in ms if m not in counts]
    out: list[dict] = []
    if counts:
        m = counts[0]
        out.append({"question": f"How many rows are in {m['table']}?", "rule": "count", "measure": m["name"], "table": m["table"]})
    for m in sums[:2]:
        out.append({"question": f"What is {m['name']} in {m['table']}?", "rule": "total", "measure": m["name"], "table": m["table"]})
    for m in sums:
        if held_links.get(m["table"]):
            d = sorted(held_links[m["table"]], key=str.lower)[0]
            out.append({"question": f"What is {m['name']} in {m['table']} by {d}?", "rule": "by", "measure": m["name"],
                        "table": m["table"], "by": d})
            break
    return out[:MAX_SUGGEST]


def ask(client: AgentClient, sid: str, who: str, agent: str, question) -> dict:
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_QUESTION:
        return {"error": f"Type a question, at most {MAX_QUESTION} characters.", "kind": "bad_request"}
    ws = _workspace(sid, who)
    if not ws:
        return {"error": "Choose a workspace in the guided path first.", "kind": "choose_data"}
    wid = client.workspace_id(ws)
    hit = next((a for a in client.list_agents(wid) if a["id"] == agent), None)
    if hit is None:                          # only a data agent listed in the chosen workspace is asked
        return {"error": "That data agent is not in the chosen workspace.", "kind": "not_found"}
    got = client.ask(wid, hit["id"], question.strip())
    return {"answer": str(got.get("answer") or "")[:20000], "agent": hit["name"], "agent_id": hit["id"], "workspace": ws,
            "signed_in": True, "experimental": True}


# ------------------------------------------------------------------ the pane's page parts ----------------------------

def page_parts() -> dict | None:
    """What the /app page gains while the switch is on: an empty place for the pane (agent.js draws it into the chat
    column), the pane's stylesheet and script. None while the switch is off, so the page is byte for byte as before."""
    if not on():
        return None
    from .guided_studio import STATIC_SUB, on as studio_on, studio_version
    v = studio_version()
    tokens = "" if studio_on() else f'<link rel="stylesheet" href="/static/{STATIC_SUB}/studio.css?v={v}">'   # the view's tokens
    return {"head": tokens + f'<link rel="stylesheet" href="/static/{STATIC_SUB}/agent.css?v={v}">',
            "body": '  <div class="agent-root" id="agent-root" data-api="/app/api/agent" hidden></div>',
            "script": f'\n<script src="/static/{STATIC_SUB}/agent.js?v={v}" defer></script>'}
