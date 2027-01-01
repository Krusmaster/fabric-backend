"""Round COPREAD1, 1 January 2027: who can ask AI about a semantic model, and where (docs/AI-REACH.md).

Behind the operator switch KRUSGRAPH_AI_REACH (off by default; off, no answer changes and nothing more is read).

A new semantic model is open from the start: people with only read permission can ask Copilot, a data agent and
Microsoft's remote MCP tools about it, until someone with write permission turns that off for that model. Few people know
it when they create one. So the draft, the dry run and the create's answer say it in one short part, `ai_reach`, and
verify_build reads back what the setting says now. Krusgraph never changes the setting: the clicks and the REST call are
text for a person.

Facts, all from Microsoft Learn, read 1 January 2027:

  SETTING   "Allow any person with only read permissions to use AI (for example, Copilot, Microsoft's MCP tools) on this
            model and its related reports"; "By default, this setting is enabled"; the surfaces it covers; "Copilot access
            settings aren't inherited across semantic models"; people with build and write permission still reach a
            restricted model by its address; search can take about 15 minutes to follow.
  COPILOT   standalone Power BI Copilot and Copilot in apps are retired on January 15, 2027; row- and object-level security
            continue to apply; the tenant settings an administrator has.
  UPDATE    PATCH .../datasets/{id} with copilotSettings.allowCopilotForReaders "Enabled" or "Disabled"; write permission on
            the model, Dataset.ReadWrite.All. "Default" cannot be sent: 400.
  GET       copilotSettings comes back "only ... for callers with Write permission on the dataset"; Dataset.Read.All is
            enough, which verify_build already has. No permission is added for this.
  RLS       "Users with write permission on the semantic model can read data ... regardless of ... RLS roles".
  AGENT     a data agent needs Read on the model only, and RLS still applies.

Where the pages disagree: SETTING names the remote MCP tools among what people with only read permission reach, while the
remote server's own page (REMOTE) asks for build permission. The answer follows SETTING, and the docs say both.
"""
from __future__ import annotations

import json
import os

SWITCH = "KRUSGRAPH_AI_REACH"
_L = "https://learn.microsoft.com/en-us/"
READ = "1 January 2027"
SETTING = {"title": "Use Copilot with semantic models in Power BI, control Copilot access", "read": READ,
           "url": _L + "power-bi/create-reports/copilot-semantic-models#control-copilot-access-for-semantic-models"}
COPILOT = {"title": "Microsoft Copilot in Power BI and Fabric (preview)", "url": _L + "fabric/iq/connectors/copilot-power-bi-fabric", "read": READ}
UPDATE = {"title": "Datasets - Update Dataset In Group", "url": _L + "rest/api/power-bi/datasets/update-dataset-in-group", "read": READ}
GET = {"title": "Datasets - Get Dataset In Group", "url": _L + "rest/api/power-bi/datasets/get-dataset-in-group", "read": READ}
RLS = {"title": "Semantic model permissions and row-level security", "read": READ,
       "url": _L + "power-bi/connect-data/service-datasets-permissions#semantic-model-permissions-and-row-level-security-rls"}
AGENT = {"title": "Share a Fabric data agent", "url": _L + "fabric/data-science/data-agent-sharing", "read": READ}
REMOTE = {"title": "Get started with the remote Power BI MCP server", "read": READ,
          "url": _L + "power-bi/developer/mcp/remote-mcp-server-get-started"}

NAME = ("Allow any person with only read permissions to use AI (for example, Copilot, Microsoft's MCP tools) on this model and "
        "its related reports")
SURFACES = ("Copilot in Power BI: beside a report, in apps and on its own page (Microsoft ends the last two on 15 January 2027)",
            "Microsoft 365 Copilot Chat and Cowork", "Fabric data agents", "Microsoft's remote MCP tools")
BUILT_ON_TOP = "A model built on top of this one does not take over the choice. Each model has its own setting."
OTHERS = "People with write or build permission reach the model anyway."
SECURITY = ("Row-level security still applies when someone asks Copilot or a data agent, but not to people with write permission on "
            "the model, who can read every row.")
TENANT = ("Whether Copilot is there at all is decided by your Fabric administrator, in the tenant settings. This setting is for "
          "one model.")
CLICKS = ("In Fabric, open the workspace and the semantic model's settings.",
          "Open Explore and AI access.",
          f"Turn off “{NAME}”.")
MODEL_ID = "{the model's id}"
ENABLED, DISABLED, DEFAULT = "Enabled", "Disabled", "Default"


def on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in {"1", "true", "yes", "on"}


def call_text(workspace_id: str, model_id: str = "") -> dict:
    """The REST call as text, for a person to run with their own sign-in (UPDATE)."""
    return {"method": "PATCH", "url": f"https://api.powerbi.com/v1.0/myorg/groups/{workspace_id or '{the workspace id}'}/datasets/{model_id or MODEL_ID}",
            "body": json.dumps({"copilotSettings": {"allowCopilotForReaders": DISABLED}}),
            "needs": "write permission on the model, and the permission Dataset.ReadWrite.All",
            "run_by": "you: Krusgraph does not send it"}


def personal(plan, parts: dict[str, str]) -> dict[str, list[str]]:
    """{table: columns} of the drafted model whose names look like personal data, by the rules that mask sample rows
    (privacy.personal_columns). Read on the model's own tables, and on the source's for a table of the same name."""
    from . import privacy
    from .model_compare import from_tmdl
    from .schema import Schema, Table, Column
    drafted = from_tmdl(parts)["tables"]
    s = Schema(schema=plan.schema.schema)
    for name, t in drafted.items():
        types = {c.name.lower(): c.data_type for x in plan.schema if x.name == name for c in x.columns}
        cols = [Column(c, types.get(c.lower(), "")) for c in t["columns"]]
        if cols:
            s.tables[name] = Table(name, cols, [], [], schema=s.schema)
    found = set(privacy.personal_columns(s))
    have = {(t, c.lower()): c for t, x in drafted.items() for c in x["columns"]}
    found |= {(t, have[(t, c.lower())]) for t, c in privacy.personal_columns(plan.schema) if (t, c.lower()) in have}
    out: dict[str, list[str]] = {}
    for t, c in sorted(found):
        out.setdefault(t, []).append(c)
    return out


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _personal_said(found: dict[str, list[str]]) -> str:
    n = sum(len(v) for v in found.values())
    names = list(found)
    shown = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
    return (f"{_count(n, 'column looks', 'columns look')} like personal data by name, in {_count(len(names), 'table', 'tables')}: {shown}. "
            "They can be asked about too.")


def part(plan, parts: dict[str, str], name: str, workspace_id: str = "", model_id: str = "", created: bool = False) -> dict:
    """The answer's `ai_reach`: the sentences first, the detail under them. `model_id` is known for a model that exists or
    was just created; `created` says it was created by this call."""
    found = personal(plan, parts)
    exists = bool(model_id) and not created
    first = (f"Unless someone has turned it off for {name}, people with only read permission can ask AI about it."
             if exists else
             f"From the start, people with only read permission on {name} can ask AI about it.")
    said = [first, "It reaches: " + "; ".join(SURFACES) + "."]
    if found:
        said.append(_personal_said(found))
    said += [OTHERS, BUILT_ON_TOP, SECURITY]
    out = {"said": " ".join(said), "who": first, "where": list(SURFACES), "others": OTHERS, "built_on_top": BUILT_ON_TOP,
           "row_level_security": SECURITY}
    if found:
        out["personal_data"] = {"columns": sum(len(v) for v in found.values()), "tables": found, "said": _personal_said(found),
                                "how_found": "by name only, with the rules that mask sample rows; no value was read"}
    out["turn_it_off"] = {"in_fabric": list(CLICKS), "or_by_rest": call_text(workspace_id, model_id),
                          "then": "Search in Copilot can take about 15 minutes to follow."}
    out["tenant"] = TENANT
    out["changed_by_krusgraph"] = "nothing: the setting is yours to choose"
    out["sources"] = [SETTING, COPILOT, UPDATE, RLS, AGENT]
    return out


def line(reach: dict) -> str:
    """One or two sentences for a card: who, personal data if any, and where it is turned off."""
    found = (reach.get("personal_data") or {}).get("said")
    return " ".join(x for x in (reach["who"], found, "You can turn it off for this model in its settings, under Explore and AI access.") if x)


def read_back(dataset: dict | None, name: str, error: str = "") -> dict:
    """verify_build: what the setting says now, from Get Dataset In Group's answer. Never a verdict: the setting is a
    choice, not a fault, so the line's state does not change."""
    value = ((dataset or {}).get("copilotSettings") or {}).get("allowCopilotForReaders")
    if value == DISABLED:
        state, said = "off", f"AI for people with only read permission is turned off for {name}. {OTHERS}"
    elif value in (ENABLED, DEFAULT):
        state = "on"
        said = (f"People with only read permission can ask AI about {name}" + (": nobody has changed the setting, and Microsoft's default is on."
                if value == DEFAULT else ": the setting is on.") + " You can turn it off in the model's settings, under Explore and AI access.")
    else:
        state = "not_read"
        said = (f"Whether people with only read permission can ask AI about {name} was not read: "
                + (error or "Power BI tells it only to people with write permission on the model")
                + ". Look in the model's settings, under Explore and AI access.")
    return {"state": state, "setting": value, "said": said, "source": GET}
