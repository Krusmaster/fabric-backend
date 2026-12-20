"""FD1: "Use it in Foundry", a step in /app after Create (docs/FOUNDRY-DESIGN.md, direction C with A).

After Create and the read-back, the page offers the steps a person takes in Microsoft Foundry to give a Foundry agent
what Krusgraph built, through Foundry's Fabric IQ tool (preview): the data agent, the semantic model and the ontology.
Krusgraph calls no model and does nothing in Foundry: creating the tool's connection is an Azure Resource Manager write
on the Foundry project, roles are Azure RBAC and consent is the tenant administrator's, and Krusgraph holds none of
them. This module only writes text by fixed rules: an instruction text for the Foundry agent, the names and ids of the
built items, the numbered steps, the prerequisites and the Microsoft Learn pages they come from. Every fact here is one
FOUNDRY-DESIGN.md marks Verified (Learn read on 20 December 2026); none has been tried by Krusgraph yet, and the step
says so. The same step is shown on the sample shop, marked as the sample, with the names its dry run would use.
"""
from __future__ import annotations

READ_ON = "20 December 2026"
TITLE = "Use it in Foundry"
NOT_TESTED = f"Not tested by Krusgraph yet; the steps follow Microsoft Learn (read {READ_ON})."
PREVIEW = "Foundry's Fabric IQ tool is in preview, so its steps and names can change."
NOTHING_SENT = ("Krusgraph does nothing in Foundry and calls no model: you take these steps yourself. The text below is "
                "for you to copy.")
LEAVES = ("Answers pass from Fabric to Foundry and may leave Fabric's compliance boundary or region. That is your "
          "organization's choice to make.")
SAMPLE = "This is the sample shop: nothing was built, so the names are the ones its dry run would use and there are no ids."
NO_ID = "the id Fabric gives it"
TABLES_MAX = 12

# The Learn pages the step names (FOUNDRY-DESIGN.md section 8: L3, L2, L5, L6, L7), each with its ms.date.
LEARN = (
    ("Fabric IQ tool for Foundry agents (preview)",
     "https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/fabric-iq"),
    ("Use a Fabric data agent from Foundry",
     "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-foundry"),
    ("Configure user delegation (scopes and consent)",
     "https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/configure-user-delegation"),
    ("Fabric data agent tenant settings",
     "https://learn.microsoft.com/en-us/fabric/data-science/data-agent-tenant-settings"),
    ("MCP authentication in Foundry (same tenant)",
     "https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/mcp-authentication"),
)

# The kinds the Fabric IQ tool names (L3, L4), in the order the card shows them; the data agent first
KINDS = ("data_agent", "semantic_model", "ontology")
LABEL = {"data_agent": "Data agent", "semantic_model": "Semantic model", "ontology": "Ontology"}
TYPE = {"DataAgent": "data_agent", "SemanticModel": "semantic_model", "Ontology": "ontology"}
SCOPES = {
    "data_agent": "https://analysis.windows.net/powerbi/api/DataAgent.Execute.All",
    "semantic_model": "Item.Read.All, Item.Execute.All and Dataset.Read.All on the Power BI API",
    "ontology": "Item.Execute.All and Item.Read.All on the Power BI API",
}
HOST = "api.fabric.microsoft.com"


def endpoint(kind: str, workspace_id: str, item_id: str) -> str:
    """The item's MCP endpoint in Learn's pattern (L3); the semantic model's has no item in it. The catalog's own
    answer wins over it, which the card says."""
    if kind == "data_agent":
        return f"https://{HOST}/v1/mcp/workspaces/{workspace_id}/dataagents/{item_id}/agent"
    if kind == "ontology":
        return f"https://{HOST}/v1/mcp/dataPlane/workspaces/{workspace_id}/items/{item_id}/ontologyEndpoint"
    return f"https://{HOST}/v1/mcp/fabricaihub/integrations/m365"


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def instruction(items: list[dict], source: str, schema: str, tables: list[str]) -> str:
    """The text a person pastes into the Foundry agent's instructions. Learn (L3): "Name each connected data agent and
    describe the questions it should handle." Written by fixed rules from the names, never by a model."""
    where = f"{source} (schema {schema})" if schema and schema != source else source
    shown = tables[:TABLES_MAX]
    tab = _and(shown) + (f" and {len(tables) - len(shown)} more" if len(tables) > len(shown) else "") if shown else ""
    lines = [f"You answer questions about the data of {where} in Microsoft Fabric, through the Fabric IQ tool."]
    for x in items:
        if x["kind"] == "data_agent":
            lines.append(f"- {x['name']} is a Fabric data agent. Ask it questions in words about "
                         + (f"the tables {tab}" if tab else "its tables")
                         + ": how many rows match, totals by a column, and lists of rows that meet a condition.")
        elif x["kind"] == "semantic_model":
            lines.append(f"- {x['name']} is a Power BI semantic model. Ask it for measures and totals across its "
                         "tables, by the relationships the model holds.")
        else:
            lines.append(f"- {x['name']} is a Fabric IQ ontology. Ask it how the things in the data relate to each "
                         "other.")
    lines.append("Answer only from what the tool returns, and say which item each figure came from. If the tool "
                 "returns nothing or an error, say so and do not guess a figure. Do not answer questions about data "
                 "that is not in these items.")
    return "\n".join(lines)


def steps(items: list[dict]) -> list[str]:
    """The numbered steps in Foundry, from Learn's own (L3; FOUNDRY-DESIGN.md 3.1), with the items' names."""
    agent = next((x["name"] for x in items if x["kind"] == "data_agent"), None)
    others = [f"{x['name']} ({LABEL[x['kind']].lower()})" for x in items if x["kind"] != "data_agent"]
    out = []
    if agent:
        out.append(f"In Fabric, confirm that {agent} has a published version (a draft is not enough) and that the "
                   "capacity is running.")
    else:
        out.append("In Fabric, confirm that the capacity is running.")
    out.append("In the Foundry portal, open the project and the agent. Under Tools, select Add, Browse all tools, "
               "Fabric IQ (OneLake Catalog), then Add tool.")
    if agent:
        out.append(f"In the OneLake Catalog, filter by Data agent, select {agent}, then Add. Review the connection's "
                   "remote MCP server endpoint and its authentication.")
    if others:
        out.append(f"The same tool also names a semantic model and an ontology: for {_and(others)}, select it in the "
                   "OneLake Catalog the same way and review its endpoint and authentication.")
    out.append("Paste the instruction text from this card into the agent's instructions.")
    if agent:
        out.append("If consent is asked for, an administrator grants DataAgent.Execute.All.")
    else:
        out.append("If consent is asked for, an administrator grants the scopes listed under each item.")
    out.append("Give each person who will ask at least Foundry User (or Foundry Agent Consumer to call an agent) on the "
               "project, and read access in Fabric to " + ("the data agent and to each of its data sources." if agent
                                                           else "each item and its data sources."))
    out.append("Ask one question as a person with access, and once as a person without. Learn: a permitted user gets a "
               "result and a user without access does not.")
    return out


def prerequisites(items: list[dict]) -> list[str]:
    """What must be true first, each from a Verified fact of FOUNDRY-DESIGN.md 1.1 and 1.2."""
    kinds = {x["kind"] for x in items}
    out = []
    if "data_agent" in kinds:
        out.append("A published data agent: a draft is not enough.")
    out += [
        "A paid Fabric capacity F2 or higher, or Power BI Premium P1 or higher with Fabric enabled.",
        "Fabric and Foundry in the same tenant. The data agent and its data sources on capacities in the same region, "
        "in a region with the full Fabric stack (not one with Power BI only). A Foundry project in another Azure region "
        "than the Fabric workspace gets its query results cross-region.",
        "Read access for each person who asks: to each item and to each of its data sources, with a Fabric licence "
        "that grants access to the items.",
    ]
    if "data_agent" in kinds:
        out.append("Admin consent for the delegated scope DataAgent.Execute.All "
                   "(https://analysis.windows.net/powerbi/api/DataAgent.Execute.All).")
    if "ontology" in kinds:
        out.append("For the ontology through a custom OAuth app: a one-time admin consent by a Global Administrator.")
    if "semantic_model" in kinds:
        out.append("For the semantic model: its OneLake integration turned on. Without it, Fabric's endpoint discovery "
                   "answers 404 for the model.")
    out += [
        "In Foundry: a project with a deployed model; Foundry User on the project for the developer, the agent's "
        "runtime identity and each person in OAuth flows; Foundry Project Manager to create the connection.",
        "The cross-geo processing and storage tenant settings, where the data agent tenant settings require them.",
    ]
    return out


def built_items(created: list[dict]) -> list[dict]:
    """The items of a build the Fabric IQ tool names, in KINDS order, each once by id: {kind, name, id, workspace}."""
    seen, got = set(), []
    for c in created or []:
        if not isinstance(c, dict):
            continue
        kind = TYPE.get(str(c.get("type") or ""))
        key = str(c.get("id") or "").lower()
        if kind and key and key not in seen:
            seen.add(key)
            got.append({"kind": kind, "name": str(c.get("name") or ""), "id": str(c.get("id")),
                        "workspace": str(c.get("workspace") or "")})
    return sorted(got, key=lambda x: KINDS.index(x["kind"]))


def step(items: list[dict], source: str, schema: str, tables: list[str], workspace_id: str = "",
         sample: bool = False) -> dict | None:
    """The step as the page draws it, or None when the build has no item the Fabric IQ tool names."""
    items = [x for x in items if x.get("kind") in KINDS and x.get("name")]
    if not items:
        return None
    shown = []
    for x in items:
        ws = x.get("workspace") or workspace_id
        row = {"kind": x["kind"], "label": LABEL[x["kind"]], "name": x["name"], "scopes": SCOPES[x["kind"]]}
        if sample or not x.get("id"):
            row.update(id=NO_ID, workspace=NO_ID)
        else:
            row.update(id=x["id"], workspace=ws or NO_ID, endpoint=endpoint(x["kind"], ws, x["id"]))
        shown.append(row)
    ids = []
    for r in shown:
        ids.append(f"{r['name']} ({r['label'].lower()})")
        ids.append(f"  Workspace id: {r['workspace']}")
        ids.append(f"  Item id: {r['id']}")
        if r.get("endpoint"):
            ids.append(f"  Endpoint in Learn's pattern: {r['endpoint']}")
        ids.append(f"  Scopes: {r['scopes']}")
    out = {"title": TITLE, "ids": "\n".join(ids), "sample": bool(sample), "preview": PREVIEW, "tested": NOT_TESTED, "nothing": NOTHING_SENT,
           "items": shown, "instruction": instruction(items, source, schema, list(tables or [])),
           "steps": steps(items), "prerequisites": prerequisites(items), "leaves": LEAVES,
           "endpoint_note": ("The endpoint follows Learn's pattern; the address the OneLake Catalog shows for the item "
                             "wins over it."),
           "learn": [{"label": a, "url": u} for a, u in LEARN], "read_on": READ_ON}
    if sample:
        out["sample_line"] = SAMPLE
    return out


def from_run(run: dict, created: list[dict]) -> dict | None:
    """The step after a Create in /app (guided_build.verify): the items this session built, named as built."""
    c = run.get("c") or {}
    tables = sorted(((run.get("rv") or {}).get("snapshot") or {}).get("tables") or {})
    return step(built_items(created), str(c.get("source") or ""), str(c.get("schema") or ""), tables,
                str(run.get("workspace_id") or ""))


def for_sample() -> dict:
    """The step on the sample shop: the names its dry run uses (start_flow.build_names), no ids, marked as the sample."""
    from . import demo
    from .start_flow import build_names
    names = build_names("shop", "shop")
    tables = [str(t.get("name")) for t in demo.demo_plan()["tables"] if isinstance(t, dict) and t.get("name")]
    items = [{"kind": "data_agent", "name": names["create_data_agent"]},
             {"kind": "semantic_model", "name": names["create_semantic_model"]}]
    return step(items, "shop", "shop", tables, sample=True)
