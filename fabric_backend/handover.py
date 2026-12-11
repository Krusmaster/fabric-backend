"""Hand-over lines to Microsoft's answer surfaces, for the items a Create built (round OC10+OC2, 11 December 2026).

After a Create (and in verify_build) the answer gets one "Hand-over" block: for each built item of a kind Microsoft
documents a way to ask from Copilot, the one thing a person needs to take it there. Built from public Microsoft Learn
pages only, read on 11 December 2026, each with the date the page gives (SOURCES). None of these routes has been tried
by us, and every line says so; Microsoft's own status is said as Learn states it.

  semantic model   the model's link, to open or paste into Microsoft 365 Copilot Chat. Learn ("Fabric IQ in
                   Microsoft 365 Copilot Chat", ms.date 15 September 2026): "You can paste a semantic model URL into
                   Copilot Chat to ask questions directly against the model", and data answering from Power BI content
                   in Copilot Chat is marked GA. The link is the portal address mcp_apps_build.TYPE_PATHS keeps for a
                   semantic model (datasets/{id}/details).
  ontology         the workspace id, the ontology id and the ontology's MCP URL. Learn ("Use Ontology MCP Server
                   (Preview)", ms.date 6 November 2026): https://api.fabric.microsoft.com/v1/mcp/dataPlane/workspaces/
                   <workspace-ID>/items/<ontology-item-ID>/ontologyEndpoint; preview; "A paid F2 or higher Fabric
                   capacity" (or P1 or higher with Fabric enabled); "you can't currently use Service Principal"; the URL
                   "is subject to change". The Copilot Chat page adds that ontologies "can't answer questions in Copilot
                   Chat without an explicitly published Microsoft 365 agent".
  data agent       the Publish to Agent Store step (agent_publish.COPILOT_STEP): Learn ("Consume a data agent from
                   Microsoft Copilot", ms.date 26 October 2026), done in the portal's Publish dialog; no API for it.

A line appears only for an item that was built (it has an id in the workspace); nothing here reads Fabric or writes.
"""
from __future__ import annotations

TITLE = "Hand-over"
READ_ON = "11 December 2026"
NOT_TRIED = "Not tried by us."
FABRIC_API = "https://api.fabric.microsoft.com"
KINDS = ("semantic_model", "ontology", "data_agent")
WORD_OF = {"semantic_model": "semantic model", "ontology": "ontology", "data_agent": "data agent"}

LEARN = "https://learn.microsoft.com/en-us/fabric/"
COPILOT_CHAT = {"title": "Fabric IQ in Microsoft 365 Copilot Chat", "url": LEARN + "iq/connectors/microsoft-365-copilot-overview",
                "date": "15 September 2026"}
ONTOLOGY_MCP = {"title": "Use Ontology MCP Server (Preview)", "url": LEARN + "iq/ontology/how-to-use-ontology-mcp-server",
                "date": "6 November 2026"}
AGENT_COPILOT = {"title": "Consume a data agent from Microsoft Copilot", "url": LEARN + "data-science/data-agent-microsoft-365-copilot",
                 "date": "26 October 2026"}
DATA_AGENT = {"title": "Fabric data agent creation", "url": LEARN + "data-science/concept-data-agent", "date": "11 May 2026"}
SOURCES = (COPILOT_CHAT, ONTOLOGY_MCP, AGENT_COPILOT, DATA_AGENT)
DOCS = "/docs/get-started/ask-from-copilot"

# Microsoft's status per route, as Learn states it, with the page and its date
STATUS = {
    "semantic_model": f"Microsoft's status: GA (Learn, {COPILOT_CHAT['title']}, {COPILOT_CHAT['date']}).",
    "ontology": f"Microsoft's status: preview (Learn, {ONTOLOGY_MCP['title']}, {ONTOLOGY_MCP['date']}).",
    "data_agent": f"Microsoft's status: the data agent is GA (Learn, {DATA_AGENT['title']}, {DATA_AGENT['date']}); "
                  f"the page on the Agent Store step ({AGENT_COPILOT['title']}, {AGENT_COPILOT['date']}) marks no preview.",
}


def model_link(workspace_id: str, model_id: str) -> str:
    """The semantic model's page in the Fabric portal (the address the cards' Open in Fabric uses)."""
    from .mcp_apps_build import item_url
    return item_url(workspace_id, "SemanticModel", model_id)


def ontology_mcp_url(workspace_id: str, ontology_id: str) -> str:
    """The ontology's MCP server URL in the form Learn gives (Use Ontology MCP Server (Preview))."""
    return f"{FABRIC_API}/v1/mcp/dataPlane/workspaces/{workspace_id}/items/{ontology_id}/ontologyEndpoint"


def _agent_step() -> str:
    from .agent_publish import COPILOT_STEP
    return COPILOT_STEP


def line(kind: str, name: str, workspace_id: str, item_id: str) -> dict | None:
    """One hand-over line for one built item, or None for a kind without a route or an item without an id."""
    if kind not in KINDS or not item_id or not workspace_id:
        return None
    name = str(name or item_id)
    out = {"kind": kind, "item": name, "id": item_id, "status": STATUS[kind], "tried": NOT_TRIED}
    if kind == "semantic_model":
        out["link"] = model_link(workspace_id, item_id)
        out["route"] = "Microsoft 365 Copilot Chat"
        out["said"] = (f"{name} (semantic model): to ask it in Microsoft 365 Copilot Chat, open or paste this link into "
                       f"Copilot Chat: {out['link']}. Answers come from the model's last refresh. {STATUS[kind]} {NOT_TRIED}")
        out["source"] = COPILOT_CHAT
    elif kind == "ontology":
        out.update(workspace_id=workspace_id, ontology_id=item_id, mcp_url=ontology_mcp_url(workspace_id, item_id))
        out["route"] = "the ontology's MCP server"
        out["said"] = (f"{name} (ontology): workspace id {workspace_id}, ontology id {item_id}, MCP URL {out['mcp_url']}. "
                       f"{STATUS[kind]} Learn says it needs an F2 or higher capacity (or P1 or higher with Fabric enabled), "
                       "Service Principal is not supported, and the URL can change. An ontology answers in Copilot Chat "
                       f"only through a published Microsoft 365 agent. {NOT_TRIED}")
        out["source"] = ONTOLOGY_MCP
    else:
        out["step"] = _agent_step()
        out["route"] = "the Agent Store in Microsoft 365 Copilot"
        out["said"] = f"{name} (data agent): {out['step']} {STATUS[kind]} {NOT_TRIED}"
        out["source"] = AGENT_COPILOT
    return out


def block(workspace_id: str, built: dict) -> dict | None:
    """The Hand-over block: `built` is {kind: {id, name}} or {kind: [{id, name}, ...]} of what was built. None when no
    built item has a route (a report, a pipeline, an API, or nothing built)."""
    lines = []
    for kind in KINDS:
        got = (built or {}).get(kind)
        for it in got if isinstance(got, list) else [got]:
            if isinstance(it, dict):
                ln = line(kind, str(it.get("name") or it.get("displayName") or ""), workspace_id, str(it.get("id") or ""))
                if ln:
                    lines.append(ln)
    if not lines:
        return None
    used = []
    for ln in lines:
        if ln["source"] not in used:
            used.append(ln["source"])
    if any(ln["kind"] == "data_agent" for ln in lines):
        used.append(DATA_AGENT)
    return {"title": TITLE, "lines": lines, "result_lines": [ln["said"] for ln in lines],
            "note": f"Built from public Microsoft Learn pages, read on {READ_ON}; each route is Microsoft's, and none has "
                    f"been tried by us. Which route fits: {DOCS}.",
            "sources": [dict(s) for s in used]}
