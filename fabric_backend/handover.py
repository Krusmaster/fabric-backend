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

OC13 (11 December 2026, "fewer steps from a Krusgraph data product to Microsoft's Copilot"), public sources only, each
read on 11 December 2026 with the date Learn gives as updated:
  semantic model   besides the link, a named agent in Microsoft 365 Copilot that answers from Power BI with the
                   Fabric capability (copilot_agent): Learn ("Use Fabric IQ in Microsoft 365 Agent Builder", 3 December
                   2026): "The Fabric capability in Microsoft 365 Agent Builder is generally available"; it answers
                   "by using Power BI reports and semantic models that the user can access", read-only. Two ways in,
                   shortest first: (1) the text to paste into Agent Builder (name, description, instructions, suggested
                   prompts), the steps as Learn lists them; (2) the files of an app package for the customer's admin
                   to upload (manifest.json, declarativeAgent.json with {"name": "Fabric"}, color.png, outline.png):
                   "Declarative agent schema 1.9" (30 November 2026) adds the Fabric object, a name only; the app
                   manifest's copilotAgents.declarativeAgents (Learn, "root.copilotAgents object", 25 November 2026)
                   with manifest version 1.31 as Microsoft 365 Agents Toolkit's own templates use it beside v1.9
                   (OfficeDev/microsoft-365-agents-toolkit c34ea7a, templates/vsc/common/declarative-agent-basic);
                   the upload: Learn ("Agent Registry in Microsoft 365 admin center", 10 December 2026), Agents → All
                   agents → Add agent. Learn documents no way to limit the capability to one model, so the instructions
                   name it. Krusgraph never uploads or publishes the package.
  data agent       the agent's own page in Fabric beside the Publish to Agent Store step, so the step starts there.
"""
from __future__ import annotations

import base64
import json
import struct
import uuid
import zlib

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
AGENT_BUILDER = {"title": "Use Fabric IQ in Microsoft 365 Agent Builder", "url": LEARN + "iq/connectors/agent-builder-overview",
                 "date": "3 December 2026"}
DA_SCHEMA = {"title": "Declarative agent schema 1.9 for Microsoft 365 Copilot",
             "url": "https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/declarative-agent-manifest-1.9",
             "date": "30 November 2026"}
AGENT_UPLOAD = {"title": "Agent Registry in Microsoft 365 admin center",
                "url": "https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-registry-overview#upload-custom-agent",
                "date": "10 December 2026"}
SOURCES = (COPILOT_CHAT, ONTOLOGY_MCP, AGENT_COPILOT, DATA_AGENT, AGENT_BUILDER, DA_SCHEMA, AGENT_UPLOAD)
DOCS = "/docs/get-started/ask-from-copilot"

# Microsoft's status per route, as Learn states it, with the page and its date
STATUS = {
    "semantic_model": f"Microsoft's status: GA (Learn, {COPILOT_CHAT['title']}, {COPILOT_CHAT['date']}).",
    "ontology": f"Microsoft's status: preview (Learn, {ONTOLOGY_MCP['title']}, {ONTOLOGY_MCP['date']}).",
    "data_agent": f"Microsoft's status: the data agent is GA (Learn, {DATA_AGENT['title']}, {DATA_AGENT['date']}); "
                  f"the page on the Agent Store step ({AGENT_COPILOT['title']}, {AGENT_COPILOT['date']}) marks no preview.",
}


AGENT_STATUS = f"Microsoft's status: GA (Learn, {AGENT_BUILDER['title']}, {AGENT_BUILDER['date']})."
DA_VERSION = "v1.9"
APP_MANIFEST = "1.31"
DEVELOPER = {"name": "Krusgraph", "websiteUrl": "https://krusgraph.com", "privacyUrl": "https://krusgraph.com/privacy",
             "termsOfUseUrl": "https://krusgraph.com/terms"}
ACCENT = (31, 78, 121)                                            # the colour icon's fill, #1F4E79
AGENT_BUILDER_STEPS = (
    "In Microsoft 365 Copilot, select New agent, then Skip, to open the Configure tab.",
    "Paste the name, the description and the instructions below.",
    "Under Work content, turn on Fabric (some tenants show it as Power BI).",
    "Add the suggested prompts below.",
    "Select Create. Keep the agent to yourself, or select Share.",
)
ADMIN_STEPS = (
    "Write zip_base64 to a .zip file (it holds manifest.json, declarativeAgent.json, color.png and outline.png at its "
    "root; the same files are under files to read first).",
    "In the Microsoft 365 admin center, select Agents → All agents → Add agent, choose the ZIP file and select Next.",
    "Check the name, the icon and the host products; under Publish choose who can install the agent, and under Deploy "
    "(optional) who gets it preinstalled; select Next.",
    "Choose the policy, review the permissions and select Finish deployment.",
)


def _png(size: int, rgba) -> bytes:
    """A PNG of size x size pixels, rgba(x, y) -> (r, g, b, a); standard library only."""
    raw = b"".join(b"\x00" + b"".join(bytes(rgba(x, y)) for x in range(size)) for y in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def icons() -> dict[str, bytes]:
    """The two icons the app manifest requires: color.png, a full colour 192x192, and outline.png, a 32x32 white
    outline on a transparent ground (the schema: "The border color needs to be white")."""
    def outline(x, y):
        edge = x < 3 or y < 3 or x > 28 or y > 28
        return (255, 255, 255, 255) if edge else (0, 0, 0, 0)
    return {"color.png": _png(192, lambda x, y: (*ACCENT, 255)), "outline.png": _png(32, outline)}


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def agent_text(model: str) -> dict:
    """What the named agent says about itself: name, description, instructions and suggested prompts, from the model's
    name only (Learn: keep endpoint URLs, tool names and authentication out of the instructions)."""
    return {
        "name": _cut(f"Ask {model}", 100),
        "description": _cut(f"Answers questions from the Power BI semantic model {model} with the Fabric capability of "
                            "Microsoft 365 Copilot.", 1000),
        "instructions": _cut(
            f"Use Fabric to answer business questions from the Power BI semantic model {model}. Prefer {model} over other "
            "Power BI content; when a question cannot be answered from it, say so. Ask for clarification when the measure "
            "or the time period is unclear. State the semantic model, the filters and the time period you used. Don't "
            "estimate or invent values that are not in the data.", 8000),
        "starters": [{"title": "What it covers", "text": f"Which tables and measures does {model} have?"},
                     {"title": "Latest figures", "text": f"Summarize the main figures in {model} for the latest period."},
                     {"title": "Compare", "text": f"Compare this year with last year in {model}."}],
    }


def agent_package(workspace_id: str, model_id: str, model: str) -> dict:
    """The app package's files for the customer's admin: {path: text} for the two JSON files and base64 for the icons.
    The app id is a UUID from the workspace and the model, so a package made again for the same model has the same id."""
    t = agent_text(model)
    declarative = {"$schema": f"https://developer.microsoft.com/json-schemas/copilot/declarative-agent/{DA_VERSION}/schema.json",
                   "version": DA_VERSION, "name": t["name"], "description": t["description"],
                   "instructions": t["instructions"], "capabilities": [{"name": "Fabric"}],
                   "conversation_starters": t["starters"]}
    manifest = {"$schema": f"https://developer.microsoft.com/en-us/json-schemas/teams/v{APP_MANIFEST}/MicrosoftTeams.schema.json",
                "manifestVersion": APP_MANIFEST, "version": "1.0.0",
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://krusgraph.com/copilot-agent/{workspace_id}/{model_id}")),
                "developer": dict(DEVELOPER), "icons": {"color": "color.png", "outline": "outline.png"},
                "name": {"short": _cut(t["name"], 30), "full": t["name"]},
                "description": {"short": _cut(f"Answers from the Power BI semantic model {model}.", 80),
                                "full": t["description"]},
                "accentColor": "#FFFFFF",
                "copilotAgents": {"declarativeAgents": [{"id": "declarativeAgent", "file": "declarativeAgent.json"}]}}
    files = {"manifest.json": json.dumps(manifest, indent=2, ensure_ascii=False),
             "declarativeAgent.json": json.dumps(declarative, indent=2, ensure_ascii=False)}
    pngs = icons()
    files.update({k: base64.b64encode(v).decode("ascii") for k, v in pngs.items()})
    return {"zip_name": _cut("".join(c if c.isalnum() or c in "-_" else "_" for c in f"copilot_agent_{model}"), 60) + ".zip",
            "files": files, "base64": ["color.png", "outline.png"],
            "zip_base64": base64.b64encode(_zip({**{k: v.encode("utf-8") for k, v in files.items() if k.endswith(".json")},
                                                 **pngs})).decode("ascii"),
            "admin_steps": list(ADMIN_STEPS)}


def _zip(files: dict[str, bytes]) -> bytes:
    """The four files at the root of one ZIP, with a fixed date so the same model gives the same bytes."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ("manifest.json", "declarativeAgent.json", "color.png", "outline.png"):
            z.writestr(zipfile.ZipInfo(name, date_time=(2026, 12, 11, 0, 0, 0)), files[name], zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def copilot_agent(workspace_id: str, model_id: str, model: str) -> dict:
    """A named agent in Microsoft 365 Copilot that answers from the semantic model with the Fabric capability: the text
    for Agent Builder (no admin), then the app package for the admin (the whole organization). Krusgraph uploads
    nothing."""
    t = agent_text(model)
    return {"route": "a named agent in Microsoft 365 Copilot, with the Fabric capability", "status": AGENT_STATUS,
            "tried": NOT_TRIED,
            "agent_builder": {"steps": list(AGENT_BUILDER_STEPS), **t},
            "package": agent_package(workspace_id, model_id, model),
            "needs": ("Learn: a Microsoft 365 Copilot Premium licence for whoever builds and uses the agent, access to "
                      "the model in Power BI, and the admin setting Fabric data available in M365 Copilot. The "
                      "capability cannot be limited to one model; the instructions name it."),
            "words": (f"For a named agent: paste the text below into Agent Builder, or give your admin the app package "
                      f"to upload. Krusgraph uploads nothing. {AGENT_STATUS} {NOT_TRIED}"),
            "sources": [dict(AGENT_BUILDER), dict(DA_SCHEMA), dict(AGENT_UPLOAD)]}


def model_link(workspace_id: str, model_id: str) -> str:
    """The semantic model's page in the Fabric portal (the address the cards' Open in Fabric uses)."""
    from .mcp_apps_build import item_url
    return item_url(workspace_id, "SemanticModel", model_id)


def agent_link(workspace_id: str, agent_id: str) -> str:
    """The data agent's page in the Fabric portal (the address create_data_agent's card already opens)."""
    from .mcp_apps_build import item_url
    return item_url(workspace_id, "DataAgent", agent_id)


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
        out["copilot_agent"] = copilot_agent(workspace_id, item_id, name)
        out["said"] = (f"{name} (semantic model): to ask it in Microsoft 365 Copilot Chat, open or paste this link into "
                       f"Copilot Chat: {out['link']}. Answers come from the model's last refresh. {STATUS[kind]} {NOT_TRIED} "
                       f"For a named agent that answers from it, the line has the text for Agent Builder and an app "
                       f"package for your admin; Krusgraph uploads nothing. {AGENT_STATUS} {NOT_TRIED}")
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
        out["link"] = agent_link(workspace_id, item_id)                 # OC13: the step starts on the agent's own page
        out["route"] = "the Agent Store in Microsoft 365 Copilot"
        out["said"] = f"{name} (data agent): its page in Fabric: {out['link']}. {out['step']} {STATUS[kind]} {NOT_TRIED}"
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
    if any(ln["kind"] == "semantic_model" for ln in lines):
        used += [AGENT_BUILDER, DA_SCHEMA, AGENT_UPLOAD]
    return {"title": TITLE, "lines": lines, "result_lines": [ln["said"] for ln in lines],
            "note": f"Built from public Microsoft Learn pages, read on {READ_ON}; each route is Microsoft's, and none has "
                    f"been tried by us. Which route fits: {DOCS}.",
            "sources": [dict(s) for s in used]}
