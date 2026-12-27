"""Round SW5, 1 December 2026: switch a schedule off after a dry run and a yes per item, with a receipt, and switch it
back on from that receipt. The one change cost_sweep's findings lead to that Krusgraph makes itself (docs/COST-SWEEP.md,
"Switching a schedule off, and back on").

What it changes, and only this:
  a pipeline's schedule      R3. Job Scheduler, the pipeline's own route (as pipeline_jobs.py writes the schedules
                             create_pipeline makes): PATCH .../dataPipelines/{id}/jobs/execute/schedules/{scheduleId}
                             with {"enabled": false, "configuration": <the configuration as it is>}
  a notebook's schedule      R3. Job Scheduler, the generic route: PATCH .../items/{id}/jobs/RunNotebook/schedules/
                             {scheduleId}, the same body
  a model's scheduled        R2. Power BI REST, Datasets - Update Refresh Schedule In Group: PATCH .../groups/{ws}/
  refresh                    datasets/{id}/refreshSchedule with {"value": {"enabled": false}} ("A request that disables the
                             refresh schedule should contain no other changes")
switch_on sends the same request with the previous schedule from the receipt and enabled true. Nothing else is ever
sent: no delete (of a schedule or an item), no run, no refresh, no new schedule, no description.

The person's yes, per item. A dry run (the default) reads each schedule as it is now and answers, per item, what would
change, the exact request, the permission it needs and a confirm code bound to the schedule as read. dry_run=false
changes only the items whose code is in `confirmed`; an item without its code (not in the dry run, or its schedule
changed since) is refused and nothing is sent for it. No "all" shortcut.

The receipt. Every change answers one receipt row: what (the item, the schedule, the request), when (UTC), by whom (the
signed-in user's name, from the token's name claim, as the guided app shows it), the previous schedule exactly as Fabric
or Power BI returned it, the schedule read back after the change, and how to undo (the switch_on entry to send). The
creating tools keep no store of their own: what they made is recorded on the item in Fabric and in the answer, and
verify_build reads Fabric back. This does the same: the receipt is in the answer (and as a Markdown row to keep), and the
switched-off schedule itself stays in Fabric with its configuration, which switch_on reads and compares with the receipt
before it restores it.

Nothing here talks to Fabric by itself: the server passes `fabric(method, url, json=None)` and `powerbi(method, url,
json=None)` (deploy.send with the signed-in user's token), the tests fakes.

What it rests on (read 1 December 2026):
- microsoft/fabric-rest-api-specs bc8ae82: dataPipeline/swagger.json BackgroundJobs_GetExecuteSchedule ("DataPipeline.
  Read.All or DataPipeline.ReadWrite.All or Item.Read.All or Item.ReadWrite.All") and BackgroundJobs_UpdateExecuteSchedule
  ("(DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or Item.ReadWrite.All)");
  platform/swagger.json JobScheduler_GetItemSchedule (Item.Read.All or Item.ReadWrite.All, or the item type's) and
  JobScheduler_UpdateItemSchedule ("Item.Execute.All and Item.ReadWrite.All"; read and write permission on the item);
  common/job_scheduling.json: an update takes both `enabled` and `configuration`; a schedule's `owner` is "the user
  identity that created this schedule or last modified it".
- microsoft/PowerBI-CSharp feb3439, sdk/swaggers/swagger.json: Datasets_GetRefreshScheduleInGroup (Dataset.ReadWrite.All or
  Dataset.Read.All) and Datasets_UpdateRefreshScheduleInGroup (Dataset.ReadWrite.All; "The user must be the dataset owner";
  "A request that disables the refresh schedule should contain no other changes").
- microsoft/fabric-rest-api-specs main, read 22 December 2026 (round LIVE-A): platform/definitions/platform.json
  ItemSchedule, CreateScheduleRequest and UpdateScheduleRequest now carry an optional `executionData` ("fixed static
  data, defined by the specific item job type") beside `enabled` and `configuration`. A notebook's schedule read with
  it is sent back with it unchanged, so switching it off or on keeps it; the receipt keeps it too. The data pipeline's
  own route (UpdateDataPipelineExecuteScheduleRequest) has no such field and is sent as before.
Not verified against Fabric: unit-tested with faked calls only.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

FLAG = "KRUSGRAPH_SWEEP_APPLY"           # registered only when the operator sets it; separate from KRUSGRAPH_SWEEP
_ON = {"1", "true", "yes", "on"}
FABRIC = "https://api.fabric.microsoft.com"
POWERBI = "https://api.powerbi.com/v1.0/myorg"
MAX_ITEMS = 10                            # schedules one call reads or changes
OFF, ON = "switch_off", "switch_on"
REFRESH = "refresh"                       # the second half of a model's id: its scheduled refresh
JOB_TYPES = {"DataPipeline": "Pipeline", "Notebook": "RunNotebook"}     # the generic route's job types (sweep_readers)
REFRESH_KEYS = ("days", "times", "localTimeZoneId", "notifyOption")
_GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
_TARGET = re.compile(rf"^({_GUID})/({_GUID}|{REFRESH})$")

# What each change needs: every group must be met by one scope in the token. The first scope of a group is the one
# named when it is missing.
NEEDS = {
    "DataPipeline": {"audience": "Fabric", "groups": (("DataPipeline.Execute.All", "Item.Execute.All"),
                                                      ("DataPipeline.ReadWrite.All", "Item.ReadWrite.All")),
                     "operation": "BackgroundJobs_UpdateExecuteSchedule (dataPipeline/swagger.json)"},
    "Notebook": {"audience": "Fabric", "groups": (("Item.Execute.All",), ("Item.ReadWrite.All",)),
                 "operation": "JobScheduler_UpdateItemSchedule (platform/swagger.json)"},
    "SemanticModel": {"audience": "Power BI", "groups": (("Dataset.ReadWrite.All",),),
                      "operation": "Datasets_UpdateRefreshScheduleInGroup (Power BI REST)"},
}
API_NAME = "Power BI Service"            # how Entra's API picker names both the Fabric and the Power BI API
NEVER = ("sweep_apply deletes no schedule and no item, runs or refreshes nothing and adds no schedule: it changes "
         "`enabled` on a schedule that exists, and switch_on puts the previous schedule back.")
NOTE = "Unit-tested with Fabric and Power BI faked; not yet run against a live workspace."
OWNER = ("Fabric records whoever changed a schedule last as its owner, so after the change (and after switch_on) the "
         "owner is you, not the person before; Krusgraph cannot set it back.")
PAST_START = ("Fabric says a new schedule whose start time is in the past starts a run at once; whether switching one "
              "back on does the same is not documented.")


def on(environ=None) -> bool:
    """KRUSGRAPH_SWEEP_APPLY: register sweep_apply. Read at import."""
    import os
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def target_of(item_id: str, schedule_id: str | None) -> str:
    """The id cost_sweep's findings carry and sweep_apply takes: '<item id>/<schedule id>', or '<model id>/refresh'."""
    return f"{str(item_id).lower()}/{str(schedule_id).lower() if schedule_id else REFRESH}"


def parse(target) -> tuple[str, str] | None:
    m = _TARGET.match(str(target or "").strip())
    return (m.group(1).lower(), m.group(2).lower()) if m else None


def route(workspace: str, item: dict, schedule_id: str) -> str:
    """Where the schedule is read and changed: the same address for both, so the dry run reads what the change writes."""
    typ, iid = item["type"], item["id"]
    if typ == "DataPipeline":
        return f"{FABRIC}/v1/workspaces/{workspace}/dataPipelines/{iid}/jobs/execute/schedules/{schedule_id}"
    if typ == "Notebook":
        return f"{FABRIC}/v1/workspaces/{workspace}/items/{iid}/jobs/{JOB_TYPES[typ]}/schedules/{schedule_id}"
    return f"{POWERBI}/groups/{workspace}/datasets/{iid}/refreshSchedule"


def schedule_state(typ: str, body: dict) -> dict:
    """The schedule as it is, in the form the receipt keeps and an update takes back: a Job Scheduler schedule's
    `enabled` and `configuration` exactly as Fabric returned them, a refresh schedule's `enabled` and its days, times,
    time zone and notify option exactly as Power BI returned them. The owner is shown apart (not restorable)."""
    body = body or {}
    if typ == "SemanticModel":
        return {"enabled": bool(body.get("enabled")), **{k: body[k] for k in REFRESH_KEYS if k in body}}
    out = {"enabled": bool(body.get("enabled")), "configuration": body.get("configuration")}
    if typ == "Notebook" and body.get("executionData") is not None:     # LIVE-A: kept as read (UpdateScheduleRequest)
        out["executionData"] = body["executionData"]
    return out


def request_body(typ: str, action: str, previous: dict) -> dict:
    """The one request body sent. Switching off keeps everything but `enabled` (a refresh schedule takes
    {"enabled": false} alone, as Power BI asks); switching on sends the previous schedule with enabled true."""
    if typ == "SemanticModel":
        if action == OFF:
            return {"value": {"enabled": False}}
        return {"value": {**{k: previous[k] for k in REFRESH_KEYS if k in previous}, "enabled": True}}
    out = {"enabled": action == ON, "configuration": previous.get("configuration")}
    if typ == "Notebook" and previous.get("executionData") is not None:  # LIVE-A: sent back unchanged
        out["executionData"] = previous["executionData"]
    return out


def _same_schedule(typ: str, a: dict, b: dict) -> bool:
    """The same schedule apart from `enabled`. A refresh schedule Power BI returns without days or times counts as
    the same (switch_on then sends the receipt's)."""
    if typ == "SemanticModel":
        return all(a.get(k) == b.get(k) for k in REFRESH_KEYS if k in a and k in b)
    return a.get("configuration") == b.get("configuration") and a.get("executionData") == b.get("executionData")


def code(action: str, workspace: str, target: str, state: dict, previous: dict | None = None) -> str:
    """The confirm code of one item: bound to the action, the item and its schedule as read. A schedule that changed
    after the dry run gets another code, so the old yes no longer counts."""
    key = json.dumps([action, str(workspace).lower(), target, state, previous], sort_keys=True, default=str)
    return ("off-" if action == OFF else "on-") + hashlib.sha256(key.encode()).hexdigest()[:10]


RECEIPT_FIELDS = ("action", "workspace", "target", "item", "previous", "at", "by")


def receipt_id(row: dict) -> str:
    """A digest of the receipt's own fields: switch_on refuses a receipt whose fields were changed after it was given."""
    key = json.dumps([row.get(k) for k in RECEIPT_FIELDS], sort_keys=True, default=str)
    return "rcpt-" + hashlib.sha256(key.encode()).hexdigest()[:12]


def missing_scope(typ: str, scopes: set[str] | None) -> str | None:
    """The scope to ask for when the token is known to lack one the change needs; None when it has them or is unknown."""
    if scopes is None:
        return None
    for group in NEEDS[typ]["groups"]:
        if not any(s in scopes for s in group):
            return group[0]
    return None


def needs_words(typ: str) -> str:
    return " and ".join("(" + " or ".join(g) + ")" if len(g) > 1 else g[0] for g in NEEDS[typ]["groups"])


def consent(scope: str, typ: str, why: str, app_id: str | None = None, consent_url: str | None = None) -> dict:
    """kind consent, naming the scope, as the creating tools answer it; the admin's steps and the way without it."""
    steps = [
        f"Entra admin center > App registrations > the Krusgraph MCP app{f' (application id {app_id})' if app_id else ''} > "
        "API permissions.",
        f"Add a permission > APIs my organization uses > {API_NAME} > Delegated permissions > tick {scope} > Add permissions.",
        "Grant admin consent for the organisation (the button on the same page)"
        + (f"; in another organisation its admin opens {consent_url}" if consent_url else "") + ".",
        "Reconnect Krusgraph in Claude (Settings > Connectors > Krusgraph > Disconnect, then Connect) so the new permission "
        "is in the token.",
    ]
    where = ("the model's settings > Scheduled refresh > Off" if typ == "SemanticModel"
             else "the item's Schedule pane > Off")
    return {"kind": "consent", "scope": scope, "needs": needs_words(typ), "operation": NEEDS[typ]["operation"],
            "why": why,
            "hint": f"An administrator adds the delegated permission {scope} ({API_NAME}) to the Krusgraph MCP app and grants "
                    f"admin consent, then you reconnect Krusgraph; until then switch it in Fabric yourself: {where}.",
            "admin": {"permission": scope, "api": API_NAME, "type": "Delegated", "admin_consent": True, "steps": steps},
            "manual": f"In Fabric: {where}."}


def _status(r) -> int:
    return int(getattr(r, "status_code", 0) or 0)


def _json(r) -> dict:
    try:
        return r.json() or {}
    except Exception:  # noqa: BLE001 - an empty or odd body reads as nothing
        return {}


ROLE_CODES = {"InsufficientPrivileges", "ItemNotOwnedByUser"}


def _error_code(r) -> str:
    """Fabric's errorCode, or Power BI's error.code, from a refusal's body; empty when there is none."""
    body = _json(r)
    return str(body.get("errorCode") or (body.get("error") or {}).get("code") or "") if isinstance(body, dict) else ""


def _read(call, url: str) -> tuple[dict | None, int]:
    r = call("get", url)
    return (_json(r) if _status(r) < 400 else None), _status(r)


def _describe(item: dict, sid: str) -> dict:
    out = {"id": item["id"], "name": item.get("displayName"), "type": item["type"]}
    if item["type"] != "SemanticModel":
        out["schedule_id"] = sid
    return out


def _words(item: dict, action: str) -> str:
    what = "its scheduled refresh" if item["type"] == "SemanticModel" else "this schedule"
    return (f"Switch {what} of {item.get('displayName')} ({item['type']}) off: enabled true -> false; nothing else changes."
            if action == OFF else
            f"Switch {what} of {item.get('displayName')} ({item['type']}) back on, exactly as the receipt has it: enabled "
            "false -> true.")


class _Call:
    """One item's call: who it goes to, and what the token is known to carry."""

    def __init__(self, fabric, powerbi, scopes: dict):
        self.fabric, self.powerbi, self.scopes = fabric, powerbi, scopes

    def to(self, typ: str):
        return self.powerbi if typ == "SemanticModel" else self.fabric

    def scopes_for(self, typ: str):
        return self.scopes.get(NEEDS[typ]["audience"])


def plan_item(call: _Call, workspace: str, items_by_id: dict, action: str, entry, admin: dict) -> dict:
    """One item, read as it is now: what would change, the request, the permission and the confirm code; or why not."""
    receipt = entry if isinstance(entry, dict) else None
    target = (receipt or {}).get("target") if receipt is not None else entry
    row: dict = {"target": str(target or ""), "action": action}
    got = parse(target)
    if not got:
        return {**row, "status": "refused", "kind": "bad_id",
                "why": "Not an id sweep_apply takes: '<item id>/<schedule id>' for a pipeline's or notebook's schedule, "
                       "'<model id>/refresh' for a model's scheduled refresh (cost_sweep's findings give them)."}
    iid, sid = got
    row["target"] = target = f"{iid}/{sid}"
    if receipt is not None:
        if receipt_id(receipt) != receipt.get("receipt"):
            return {**row, "status": "refused", "kind": "receipt_changed",
                    "why": "This receipt's fields do not match its id: it was changed after Krusgraph gave it. Nothing is "
                           "restored from it; switch the schedule on in Fabric, or use the receipt as given."}
        if receipt.get("action") != OFF or str(receipt.get("workspace")).lower() != str(workspace).lower():
            return {**row, "status": "refused", "kind": "receipt_mismatch",
                    "why": "switch_on takes the receipt of a switch-off in this workspace."}
    item = items_by_id.get(iid)
    if item is None:
        return {**row, "status": "refused", "kind": "not_found", "why": f"No item with id {iid} in this workspace."}
    typ = item.get("type")
    if typ not in NEEDS or (typ == "SemanticModel") != (sid == REFRESH):
        return {**row, "status": "refused", "kind": "unsupported", "item": {"id": iid, "name": item.get("displayName"), "type": typ},
                "why": "Only a pipeline's or a notebook's schedule ('<item id>/<schedule id>') and a semantic model's "
                       "scheduled refresh ('<model id>/refresh') are switched; nothing else is changed by Krusgraph."}
    url = route(workspace, item, sid)
    body, http = _read(call.to(typ), url)
    row["item"] = _describe(item, sid)
    if body is None:
        if http in (401, 403):
            return {**row, "status": "refused", "kind": "no_access", "http": http,
                    "why": "The schedule could not be read with your sign-in (HTTP %d): you need read and write permission "
                           "on the item%s." % (http, ", and to own the model" if typ == "SemanticModel" else "")}
        return {**row, "status": "refused", "kind": "not_found", "http": http,
                "why": "No such schedule on this item (HTTP %d)." % http if http == 404 else
                       "The schedule could not be read (HTTP %d); nothing is changed." % http}
    now = schedule_state(typ, body)
    row["now"] = now
    if body.get("owner"):
        row["owner_now"] = body["owner"]
    previous = now
    if action == OFF:
        if not now["enabled"]:
            return {**row, "status": "not_enabled", "says": "The schedule is not enabled: there is nothing to switch off."}
    else:
        previous = receipt["previous"]
        if now["enabled"]:
            return {**row, "status": "already_on", "says": "The schedule is enabled already: nothing to switch on."}
        if not previous.get("enabled"):
            return {**row, "status": "refused", "kind": "receipt_mismatch",
                    "why": "The receipt's previous schedule was not enabled; switch_on restores only a schedule that was on."}
        if not _same_schedule(typ, previous, now):
            return {**row, "status": "refused", "kind": "changed_since",
                    "why": "The schedule in Fabric is no longer the one switched off (its configuration differs from the "
                           "receipt's), so switching it on would not restore the previous schedule. Nothing is sent; look "
                           "at both and switch it in Fabric.", "previous": previous}
        row["previous"] = previous
    req = {"method": "PATCH", "url": url, "body": request_body(typ, action, previous)}
    row.update(status="ready", would=_words(item, action), request=req,
               needs=needs_words(typ), confirm=code(action, workspace, target, now, previous if action == ON else None))
    row["keeps"] = OWNER if action == OFF else OWNER + " " + PAST_START
    scope = missing_scope(typ, call.scopes_for(typ))
    if scope:
        row["consent"] = consent(scope, typ, f"Your sign-in token has no {scope}, so this would not be sent.", **admin)
    return row


def apply_item(call: _Call, workspace: str, planned: dict, typ: str, by: str, admin: dict, at: str | None = None) -> dict:
    """The change for one planned item the person said yes to: the request, a read back, and the receipt row."""
    req = planned["request"]
    scope = missing_scope(typ, call.scopes_for(typ))
    if scope:
        return {**planned, "status": "consent", **consent(scope, typ, f"Your sign-in token has no {scope}, so Krusgraph did "
                                                                     "not send the change; the schedule is unchanged.", **admin)}
    r = call.to(typ)("patch", req["url"], json=req["body"])
    http = _status(r)
    if http in (401, 403):
        err = _error_code(r)
        if err in ROLE_CODES:
            return {**planned, "status": "refused", "kind": "no_access", "http": http, "error_code": err,
                    "why": f"{NEEDS[typ]['audience']} refused the change (HTTP {http}, {err}): your role on the item is not "
                           "enough (read and write on the item" + (", and owning the model" if typ == "SemanticModel" else "")
                           + "). The schedule is unchanged."}
        if err == "TokenExpired":
            return {**planned, "status": "refused", "kind": "sign_in", "http": http, "error_code": err,
                    "why": "Your sign-in has expired; sign in again (reconnect Krusgraph) and run the dry run again. The "
                           "schedule is unchanged."}
        scope = NEEDS[typ]["groups"][0][0]
        return {**planned, "status": "consent", "http": http, **({"error_code": err} if err else {}),
                **consent(scope, typ, f"{NEEDS[typ]['audience']} refused the change (HTTP {http}"
                                      + (f", {err}" if err else "") + f"): it needs {needs_words(typ)}"
                                      + (" and the model's owner" if typ == "SemanticModel" else "")
                                      + ". The schedule is unchanged.", **admin)}
    if http >= 400:
        return {**planned, "status": "failed", "http": http,
                "why": f"{NEEDS[typ]['audience']} answered HTTP {http}; the schedule is as it was, as far as Krusgraph can tell."}
    back, _ = _read(call.to(typ), req["url"])
    after = schedule_state(typ, back) if back is not None else None
    action = planned["action"]
    previous = planned["now"] if action == OFF else planned["previous"]
    want_on = action == ON
    verified = after is not None and after["enabled"] == want_on and _same_schedule(typ, previous, after)
    row = {"action": action, "workspace": str(workspace).lower(), "target": planned["target"], "item": planned["item"],
           "previous": previous, "at": at or now_utc(), "by": by}
    row["receipt"] = receipt_id(row)
    row.update(after=after, verified=verified,
               request={"method": req["method"], "url": req["url"], "body": req["body"]},
               what=_words({"displayName": planned["item"]["name"], "type": typ, "id": planned["item"]["id"]}, action))
    if action == OFF:
        row["undo"] = {"tool": "sweep_apply", "switch_on": [{k: row[k] for k in ("receipt",) + RECEIPT_FIELDS}],
                       "says": "Send this receipt as switch_on (a dry run first, then its confirm code) to put the previous "
                               "schedule back exactly; or switch it on in Fabric yourself."}
    out = {**planned, "status": "switched_off" if action == OFF else "switched_on", "receipt": row}
    if not verified:
        out["check"] = ("Read back, the schedule is not as expected" if after is not None else
                        "The schedule could not be read back") + ": open it in Fabric and check it."
    return out


def markdown_row(row: dict) -> str:
    """One line of a Markdown table a person keeps: when, who, what, the previous schedule, the receipt id."""
    def cell(v) -> str:
        return str(v).replace("|", "\\|").replace("\r", " ").replace("\n", " ")
    prev = json.dumps(row.get("previous"), sort_keys=True, separators=(",", ":"))
    item = row.get("item") or {}
    return (f"| {cell(row.get('at'))} | {cell(row.get('by'))} | {cell(row.get('action'))} | {cell(item.get('name'))} "
            f"({cell(item.get('type'))}) | `{cell(row.get('target'))}` | `{cell(prev)}` | `{cell(row.get('receipt'))}` |")


MARKDOWN_HEAD = ("| When (UTC) | By | Action | Item | Id | Previous schedule | Receipt |\n"
                 "| --- | --- | --- | --- | --- | --- | --- |")


def run(fabric, powerbi, workspace: str, items: list[dict], switch_off=None, switch_on=None, dry_run: bool = True,
        confirmed=None, by: str = "", scopes: dict | None = None, admin: dict | None = None, at: str | None = None) -> dict:
    """The tool's answer. `items` is the workspace's item list; `scopes` the token's known permissions per audience
    ({"Fabric": set | None, "Power BI": set | None}); `by` the signed-in user's name for the receipts."""
    admin = admin or {}
    off = list(switch_off or [])
    back = list(switch_on or [])
    out: dict = {"dry_run": bool(dry_run), "workspace": str(workspace), "never": NEVER, "note": NOTE}
    if not off and not back:
        return {**out, "error": "Nothing to switch: give switch_off (ids from cost_sweep's findings R2 and R3) or switch_on "
                                "(the receipts of earlier switch-offs).", "kind": "nothing_named",
                "hint": "Run cost_sweep on the workspace; each R2 or R3 finding carries the switch_off ids to send here."}
    entries = [(OFF, e) for e in off] + [(ON, e) for e in back]
    if len(entries) > MAX_ITEMS:
        return {**out, "error": f"At most {MAX_ITEMS} schedules in one call; {len(entries)} were named.", "kind": "too_many",
                "hint": "Send them in smaller groups, each with its own dry run."}
    call = _Call(fabric, powerbi, scopes or {})
    by_id = {str(i.get("id") or "").lower(): {**i, "id": str(i.get("id") or "").lower()} for i in items}
    yes = {str(c).strip() for c in (confirmed or []) if str(c).strip()}
    rows, seen = [], set()
    for action, entry in entries:
        planned = plan_item(call, workspace, by_id, action, entry, admin)
        if (action, planned["target"]) in seen:
            planned = {**planned, "status": "refused", "kind": "duplicate", "why": "Named twice in this call; done once."}
            planned.pop("confirm", None)
        seen.add((action, planned["target"]))
        if dry_run or planned["status"] != "ready":
            rows.append(planned)
            continue
        if planned["confirm"] not in yes:
            rows.append({**{k: v for k, v in planned.items() if k != "confirm"}, "status": "refused", "kind": "not_confirmed",
                         "why": "No yes for this item: its confirm code is not in confirmed. It was not in the dry run, or "
                                "its schedule changed since; nothing was sent. Run the dry run again and confirm it."})
            continue
        typ = by_id[planned["item"]["id"]]["type"]
        rows.append(apply_item(call, workspace, planned, typ, by or "the signed-in user (name not in the token)", admin, at))
    out["items"] = rows
    ready = [r for r in rows if r["status"] == "ready"]
    receipts = [r["receipt"] for r in rows if r.get("receipt")]
    if dry_run:
        out["writes"] = "Nothing was written: this is a dry run."
        if ready:
            out["to_confirm"] = {
                "says": "Ask the person about each item on its own. For every item they say yes to, add its confirm code "
                        "to confirmed and call again with dry_run=false and the same switch_off / switch_on. An item "
                        "without its code is not changed.",
                "items": [{"target": r["target"], "would": r["would"], "confirm": r["confirm"]} for r in ready]}
    else:
        done = [r for r in rows if r["status"] in ("switched_off", "switched_on")]
        out["writes"] = (f"{len(done)} schedule(s) changed; each has a receipt below." if done
                         else "Nothing was written.")
    if receipts:
        out["receipts"] = receipts
        out["receipt_markdown"] = MARKDOWN_HEAD + "\n" + "\n".join(markdown_row(x) for x in receipts)
        out["keep"] = ("Keep the receipts: switch_on takes them back. Krusgraph keeps no copy; the switched-off schedule "
                       "itself stays in Fabric with its configuration.")
    consents = [r.get("consent") or r for r in rows if r["status"] == "consent" or r.get("consent")]
    if consents and not receipts:                        # kind consent, naming the scope, as the creating tools answer
        out.update(kind="consent", scope=consents[0]["scope"], hint=consents[0]["hint"])
        if not dry_run:
            out["error"] = ("The change needs a permission your sign-in token does not carry: " + consents[0]["scope"]
                            + ". Nothing was changed.")
    return out
