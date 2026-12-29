"""What is missing? (round AUTO2, 14 December 2026): before the start path reads any table, what blocks this workspace.

Why. A first user who meets a workspace without a capacity, a paused capacity, no lakehouse, a lakehouse without
schemas or a missing consent learned it only when a read failed, as one error kind at a time. The start path now says
it first, as one block, `missing`, on the "Your data" stage (workspace, source, schema): one row per need, each with

    state       ok, missing, or not verified (what Krusgraph cannot read is never called ok)
    who         the role that fixes it
    click_path  the path in Microsoft's screens, in words (portal addresses change; only stable links are given)
    learn       the Microsoft Learn page
    call        where Learn documents an API for it: the call to copy (method, url, body), for the person who holds the
                right to send it with their own sign-in. Never a token, and never sent by Krusgraph.

Read-only and no new permission: built from what the start tool reads anyway or can read with the scopes it has
(the workspace list with each workspace's capacityId; the sources; the source item's properties, where a lakehouse
created with schemas carries defaultSchema) and from the kind of an error a read answered (errors.py). Whether an
assigned capacity is Active is not readable without Capacity.Read.All, which the app does not ask for (access.py), so
that row stays "not verified" until a read of the tables answers, or answers kind capacity.

Pure: no Fabric, no SQL. server._start_missing gathers the inputs.
"""
from __future__ import annotations

from .errors import (FABRIC_API, LEARN_TRIAL, capacity_case, capacity_fixes, docs_url, site_origin)

OK, MISSING, UNVERIFIED = "ok", "missing", "not verified"
TITLE = "What is missing?"
LEARN_SCHEMAS = "https://learn.microsoft.com/fabric/data-engineering/lakehouse-schemas"
LEARN_CREATE_LAKEHOUSE = "https://learn.microsoft.com/fabric/data-engineering/create-lakehouse"
LEARN_CREATE_LAKEHOUSE_CALL = "https://learn.microsoft.com/rest/api/fabric/lakehouse/items/create-lakehouse"
LEARN_CONSENT = "https://learn.microsoft.com/entra/identity/enterprise-apps/grant-admin-consent"
LEARN_ROLES = "https://learn.microsoft.com/fabric/fundamentals/give-access-workspaces"
BLOCKS_READING = ("capacity", "capacity_active", "source", "consent", "access")


def _row(need: str, label: str, state: str, why: str, **more) -> dict:
    return {"need": need, "label": label, "state": state, "why": why, **{k: v for k, v in more.items() if v}}


def _lakehouse_call(workspace_id: str) -> dict:
    return {"method": "POST", "url": f"{FABRIC_API}/v1/workspaces/{workspace_id or '{workspaceId}'}/lakehouses",
            "body": {"displayName": "<a new name>", "creationPayload": {"enableSchemas": True}},
            "scopes": "Item.ReadWrite.All or Lakehouse.ReadWrite.All", "learn": LEARN_CREATE_LAKEHOUSE_CALL,
            "note": "Sent by a Contributor of the workspace with their own sign-in. Through the API schemas are off "
                    "unless enableSchemas is true."}


def rows(workspace: dict | None = None, sources: list | None = None, item: dict | None = None,
         failed: dict | None = None, source: str | None = None) -> list[dict]:
    """One row per need. `workspace` {id, name, capacity_id} as list_workspaces reads it (None: not read); `sources`
    the workspace's sources (None: not read, or one is already chosen); `item` the chosen source as server._resolve_source
    reads it (schemas_enabled); `failed` the {kind, error, capacity_case?} of a read that failed; `source` the chosen
    source's name."""
    kind = str((failed or {}).get("kind") or "")
    wid = str((workspace or {}).get("id") or "")
    out: list[dict] = []

    # 1. consent and sign-in: the start tool's own reads went through, or they did not
    if kind == "consent":
        from . import approval                                     # CONSENT1: the link and the text to send, with it
        ask = approval.fields()
        out.append(_row("consent", "Your organisation's approval of Krusgraph", MISSING,
                        "Microsoft Entra answered that your organisation has not approved the app yet.",
                        who="An Entra administrator (Cloud Application Administrator or Application Administrator, "
                            "among others)",
                        click_path=("Your Entra administrator opens the approval link, signs in and selects Accept. "
                                    "Then sign in again." if ask else
                                    "An Entra administrator grants admin consent for the app. Then sign in again."),
                        learn=LEARN_CONSENT, **ask))
    elif kind in ("sign_in", "mfa"):
        out.append(_row("consent", "A valid sign-in", MISSING, "The sign-in was refused or has expired.",
                        who="You", click_path="Your MCP client → the connector → Reconnect, and finish the Microsoft sign-in",
                        learn=docs_url("first-time-errors")))
    elif workspace is not None or sources is not None or item is not None:
        out.append(_row("consent", "Your organisation's consent for Krusgraph", OK,
                        "The workspaces were read with your sign-in, so consent for reading is in place. A create that "
                        "needs a permission not yet granted says so (kind consent) and its dry run still works."))
    else:
        out.append(_row("consent", "Your organisation's consent for Krusgraph", UNVERIFIED,
                        "Nothing was read on this step yet."))

    # 2. access to the workspace
    if kind == "no_access":
        out.append(_row("access", "A role in the workspace", MISSING,
                        "Fabric answered that this account has no access (HTTP 403).",
                        who="A workspace admin", click_path="Fabric → the workspace → Manage access → Add people or "
                                                            "groups → Viewer to read and plan, Contributor to create",
                        learn=LEARN_ROLES))

    # 3. a capacity assigned to the workspace, and 4. whether it is active
    case = str((failed or {}).get("capacity_case") or "") or (capacity_case("", str((failed or {}).get("error") or ""))
                                                               if kind == "capacity" else "")
    if workspace is not None and not workspace.get("capacity_id"):
        case = "no_capacity"
    if case == "no_capacity":
        fixes = capacity_fixes("no_capacity", wid)
        out.append(_row("capacity", "A Fabric capacity for the workspace", MISSING,
                        "The workspace is not assigned to any capacity, so no table can be read or built in it.",
                        who=fixes[0]["who"], click_path=fixes[0]["click_path"], learn=fixes[0]["learn"],
                        call=fixes[0]["call"], also={"fix": fixes[1]["fix"], "click_path": fixes[1]["click_path"],
                                                     "learn": LEARN_TRIAL}))
    else:
        if workspace is not None:
            out.append(_row("capacity", "A Fabric capacity for the workspace", OK, "The workspace is assigned to a capacity."))
        elif kind != "capacity":
            out.append(_row("capacity", "A Fabric capacity for the workspace", UNVERIFIED,
                            "The workspace list could not be read on this step."))
        if kind == "capacity":
            resume, assign = capacity_fixes("not_active", wid)
            out.append(_row("capacity_active", "An active capacity for the workspace", MISSING,
                            "Fabric answered that the workspace's capacity is not active (paused or suspended). Another "
                            "capacity may well be active.",
                            who=f"{resume['who']}; or {assign['who'][0].lower() + assign['who'][1:]}",
                            click_path=f"{resume['click_path']} (resumes its billing too); or {assign['click_path']}",
                            learn=resume["learn"], call=assign["call"]))
        else:
            out.append(_row("capacity_active", "An active capacity for the workspace", UNVERIFIED,
                            "Krusgraph does not ask for Capacity.Read.All, so it cannot read whether a capacity is "
                            "paused; the first read of the tables shows it (kind capacity names the two fixes)."))

    # 5. something to read: a lakehouse, warehouse, SQL database or mirrored database
    if source:
        out.append(_row("source", "A lakehouse, warehouse or mirrored database", OK, f"{source} is chosen."))
    elif isinstance(sources, list) and not sources:
        out.append(_row("source", "A lakehouse, warehouse or mirrored database", MISSING,
                        "The workspace has no lakehouse, warehouse, SQL database or mirrored database to read.",
                        who="A Contributor of the workspace",
                        click_path="Fabric → the workspace → New item → Lakehouse → a name, with Lakehouse schemas ticked "
                                   "→ Create; then load or shortcut the tables into it",
                        learn=LEARN_CREATE_LAKEHOUSE, call=_lakehouse_call(wid)))
    elif isinstance(sources, list):
        out.append(_row("source", "A lakehouse, warehouse or mirrored database", OK,
                        f"{len(sources)} to choose from."))
    else:
        out.append(_row("source", "A lakehouse, warehouse or mirrored database", UNVERIFIED,
                        "The sources could not be read on this step."))

    # 6. schemas in a lakehouse (does not block reading; gold views need it)
    if isinstance(item, dict) and item.get("type", "Lakehouse") == "Lakehouse" and "schemas_enabled" in item:
        if item["schemas_enabled"]:
            out.append(_row("schemas", "Lakehouse schemas", OK, "The lakehouse was created with schemas."))
        else:
            out.append(_row("schemas", "Lakehouse schemas", MISSING,
                            "The lakehouse was created without schemas. Reading and checking work (everything is in "
                            "dbo); gold views (materialized lake views) need a lakehouse with schemas, and Learn says a "
                            "lakehouse cannot be converted yet.",
                            who="A Contributor of the workspace",
                            click_path="Fabric → the workspace → New item → Lakehouse → keep Lakehouse schemas ticked → "
                                       "Create; the build can then write silver and gold there",
                            learn=LEARN_SCHEMAS, call=_lakehouse_call(wid), blocks="gold views only"))
    return out


def block(workspace: dict | None = None, sources: list | None = None, item: dict | None = None,
          failed: dict | None = None, source: str | None = None) -> dict:
    """The start answer's `missing`: the rows, what blocks reading the tables, and one sentence to say first."""
    got = rows(workspace, sources, item, failed, source)
    blocking = [r["need"] for r in got if r["state"] == MISSING and r["need"] in BLOCKS_READING]
    first = next((r for r in got if r["need"] in blocking), None)
    if first:
        say = (f"Before I read any table: {first['label'][0].lower() + first['label'][1:]} is missing. "
               f"{first['why']} Who fixes it: {first.get('who', 'see the row')}"
               + (f", at {first['approval_link']} (Microsoft's page)." if first.get("approval_link") else "."))
    else:
        say = "Nothing found that blocks reading the tables" + (
            "; whether the capacity is active shows on the first read." if any(
                r["need"] == "capacity_active" and r["state"] == UNVERIFIED for r in got) else ".")
    return {"title": TITLE, "rows": got, "blocking": blocking, "say": say, "changes_nothing": True,
            "note": "Read only. Krusgraph never assigns or resumes a capacity, grants consent or creates a lakehouse "
                    "from this list; each call shown is for the person who holds the right to send it."}
