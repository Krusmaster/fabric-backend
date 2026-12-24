"""Round ARCH1, 22 December 2026: an Archive step between "Turn off" and "Delete from Fabric" on the data product page.

Behind KRUSGRAPH_ARCHIVE (off by default). When it is off nothing here runs: the route answers kind off and the page
shows no Archive button. Archive and Restore are actions of POST /workload/v1/product (workload_api.run_product), the
same path as Retire, without the MCP server; no MCP tool calls this.

Archive does four things to each chosen item, in this order, as the signed-in user:
  1. saves the item's definition (Get Item Definition) into the receipt; when the definition cannot be read nothing
     else is done to that item;
  2. moves the item into the folder "_Archive" at the top of the same workspace (Create Folder once when there is
     none, then Move Item);
  3. switches off its enabled schedules (Job Scheduler), keeping their configuration, as sweep_apply does;
  4. writes a receipt: what, when, by whom, the folder before, each schedule as it was, the definition, and a digest of
     the receipt's own fields (restore refuses a receipt that was changed).
Restore takes the receipt back: moves the item to the folder it was in (the top of the workspace when it was there, or
when that folder is gone), switches the schedules the archive switched off back on with the configuration from the
receipt, and then reads Fabric again (Get Item, Get Item Schedule) and says per item whether Fabric now matches.

Which items: only items in this Krusgraph item's outputs.json (product_life._targets) whose Fabric description carries
Krusgraph's plan marker (workload_api.MARK; the founder's decision of 22 December 2026, as for Retire), of a type
Krusgraph makes (product_life.DELETABLE). The data items (product_life.NEVER: lakehouse, warehouse, SQL database,
mirrored database, eventhouse and the others) are never archived. At most MAX_ITEMS per call. Nothing is ever deleted.

How it is confirmed: a dry run first (the default), which only reads (List Items, Get Item, List Folders, List Item
Schedules) and lists, per item, every request the real call would send. The real call needs the dry run's confirm code
(bound to the items, their folder and their schedules as read) and the data product's name typed by the person; it
reads everything again and refuses when anything changed since the dry run.

What it rests on (Microsoft Learn, Fabric REST API, read 22 December 2026):
- "Folders - Create Folder" (core/folders/create-folder): marked "This API is part of a Preview release and is provided
  for evaluation and development purposes only. It may change based on feedback and is not recommended for production
  use." POST /v1/workspaces/{ws}/folders {displayName}; Workspace.ReadWrite.All; Contributor or higher; errors
  FolderDisplayNameAlreadyInUse, WorkspaceNotSupported, TooManyFolders. "Folders - List Folders" is in the same preview.
- "Items - Move Item" (core/items/move-item): POST /v1/workspaces/{ws}/items/{id}/move {targetFolderId}; "Moves the
  specified item to a folder within the same workspace"; without targetFolderId "the workspace is used as the
  destination folder"; Workspace.ReadWrite.All; Contributor or higher; errors ItemNotFound, FolderNotFound,
  CannotMoveChildOnly. The page itself carries no preview note; it moves into folders, which are preview.
- "Items - Get Item" (core/items/get-item): the item's folderId. "Items - Get Item Definition"
  (core/items/get-item-definition): Item.ReadWrite.All or the item type's ReadWrite.All.
- "Job Scheduler - List Item Schedules" (core/job-scheduler/list-item-schedules): GET .../items/{id}/jobs/{jobType}/
  schedules; Item.Read.All or Item.ReadWrite.All (or the item type's). Switching a schedule off and on is sweep_apply's
  request (Update Item Schedule, or the pipeline's own route), with sweep_apply's permissions (sweep_apply.NEEDS).
- No new Entra permission. Move Item and Create Folder need Workspace.ReadWrite.All, which only the workload's own app
  asks for (access.WORKLOAD_ONLY, FOLDER1); switching a schedule needs DataPipeline.Execute.All (opt-in) or
  Item.Execute.All (not requested). Without them the dry run says which permission is missing and the item is left alone.
Not run against a live workspace yet: unit-tested with a fake Fabric only (tests/test_arch1_archive.py).
"""
from __future__ import annotations

from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

import base64
import hashlib
import json
import os
from datetime import datetime, timezone

from . import product_life as life, sweep_apply as sw

FLAG = "KRUSGRAPH_ARCHIVE"
_ON = {"1", "true", "yes", "on"}
FABRIC = life.FABRIC
FOLDER = "_Archive"
MAX_ITEMS = 10
MOVE_SCOPE = "Workspace.ReadWrite.All"
NEW_FOLDER = "<id of the new _Archive folder>"      # stands for the folder id in a dry run when the folder is not there yet
MOVE_DOC = "https://learn.microsoft.com/rest/api/fabric/core/items/move-item"
FOLDER_DOC = "https://learn.microsoft.com/rest/api/fabric/core/folders/create-folder"
PREVIEW = ("Fabric's folders API is a preview (Microsoft Learn, \"Folders - Create Folder\": \"not recommended for "
           "production use\"); it may change.")
KEEPS = ("Archive deletes nothing: the item, its configuration and its data stay in the workspace, in the folder "
         f"{FOLDER}, with its schedules switched off. Restore puts it back. " + life.KEEP_DATA)
NO_MARK = "not built by Krusgraph (no plan marker), left as it is"
RECEIPT_FIELDS = ("action", "item", "folder_before", "archive_folder", "schedules", "definition_digest", "at", "by")


class Refused(life.Refused):
    """An archive or restore that cannot go ahead; kind says which (bad_input, folders_unavailable, consent, off)."""

    def __init__(self, message: str, kind: str = "bad_input", hint: str = ""):
        super().__init__(message)
        self.kind, self.hint = kind, hint


def on(environ=None) -> bool:
    """KRUSGRAPH_ARCHIVE: the Archive step is offered. Off by default."""
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _status(r) -> int:
    return int(getattr(r, "status_code", 0) or 0)


def _json(r) -> dict:
    try:
        body = r.json()
    except Exception:  # noqa: BLE001 — an empty body reads as nothing
        return {}
    return body if isinstance(body, dict) else {}


def _code(r) -> str:
    b = _json(r)
    return str(b.get("errorCode") or (b.get("error") or {}).get("code") or "")


# ------------------------------------------------------------------ reading Fabric ------------------------------------

def _folders_refusal(r, doing: str) -> Refused:
    code, status = _code(r), _status(r)
    if status in (401, 403):
        return Refused(f"Fabric refused {doing} (HTTP {status}{', ' + code if code else ''}). Archive needs "
                       f"{MOVE_SCOPE} and the Contributor role (or higher) on the workspace. Nothing was changed.",
                       "consent", "Turn off (step 1) still works without it. " + _consent_hint())
    return Refused(f"Fabric's folders API is not available here (HTTP {status}{', ' + code if code else ''}, while "
                   f"{doing}), so Krusgraph cannot make or use the folder {FOLDER}. Nothing was changed. {PREVIEW}",
                   "folders_unavailable",
                   "Turn off (step 1) still works. Archive needs a workspace that supports folders; try again later, "
                   f"or move the item into a folder in Fabric yourself ({MOVE_DOC}).")


def _consent_hint() -> str:
    return (f"{MOVE_SCOPE} is asked for by the Krusgraph workload's own app since 18 December 2026; an organisation that "
            "gave admin consent before that date grants it again.")


def archive_folder(http, ws: str) -> dict | None:
    """The folder _Archive at the top of the workspace (List Folders, preview), or None. Raises Refused when Fabric's
    folders API does not answer."""
    url, pages = f"{FABRIC}/v1/workspaces/{ws}/folders?recursive=false", 0
    while url and pages < 20:
        try:
            r = http("get", url)
        except Exception as exc:  # noqa: BLE001
            raise Refused(f"Fabric's folders API did not answer ({exc}). Nothing was changed.", "folders_unavailable",
                          "Try again in a minute.") from exc
        if _status(r) >= 400:
            raise _folders_refusal(r, "listing the workspace's folders")
        body = _json(r)
        for f in body.get("value") or []:
            if isinstance(f, dict) and not f.get("parentFolderId") and f.get("displayName") == FOLDER and f.get("id"):
                return {"id": f["id"], "name": FOLDER}
        url, pages = _next_page(body, url), pages + 1
    return None


def folder_exists(http, ws: str, folder_id: str) -> bool:
    r = http("get", f"{FABRIC}/v1/workspaces/{ws}/folders/{folder_id}")
    return _status(r) < 400 and bool(_json(r).get("id"))


def get_item(http, ws: str, item_id: str) -> dict | None:
    r = http("get", f"{FABRIC}/v1/workspaces/{ws}/items/{item_id}")
    if _status(r) == 404:
        return None
    if _status(r) >= 400:
        raise Refused(f"Fabric did not give the item {item_id} (HTTP {_status(r)}). Nothing was changed.")
    return _json(r)


def schedules(http, ws: str, item: dict) -> list[dict]:
    """The item's Job Scheduler schedules (List Item Schedules), as {id, enabled, configuration}; [] for a type with no
    job Krusgraph knows (sweep_apply.JOB_TYPES)."""
    job = sw.JOB_TYPES.get(item.get("type") or "")
    if not job:
        return []
    out, url, pages = [], f"{FABRIC}/v1/workspaces/{ws}/items/{item['id']}/jobs/{job}/schedules", 0
    while url and pages < 10:
        r = http("get", url)
        if _status(r) >= 400:
            raise Refused(f"Fabric did not list the schedules of {item.get('name') or item['id']} (HTTP {_status(r)}). "
                          "Nothing was changed.", "consent" if _status(r) in (401, 403) else "bad_input")
        body = _json(r)
        out += [{"id": s["id"], "enabled": bool(s.get("enabled")), "configuration": s.get("configuration")}
                for s in body.get("value") or [] if isinstance(s, dict) and life.GUID.match(str(s.get("id") or ""))]
        url, pages = _next_page(body, url), pages + 1
    return out


# ------------------------------------------------------------------ the plan (dry run) --------------------------------

def _move_call(ws: str, item_id: str, folder_id: str | None) -> dict:
    return {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/items/{item_id}/move",
            "json": {"targetFolderId": folder_id} if folder_id else {}}


def _schedule_call(ws: str, item: dict, s: dict, action: str) -> dict:
    return {"method": "PATCH", "url": sw.route(ws, item, s["id"]),
            "json": sw.request_body(item["type"], action, {"configuration": s.get("configuration")})}


def _definition_call(ws: str, item_id: str) -> dict:
    return {"method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/items/{item_id}/getDefinition", "json": None}


def _token(action: str, product: str, rows: list[dict], folder) -> str:
    key = json.dumps([action, product, folder, sorted([[r["id"], r.get("folder_before"), r.get("schedules")] for r in rows],
                                                      key=lambda x: x[0])], sort_keys=True, default=str)
    return action[:3] + "-" + hashlib.sha256(key.encode()).hexdigest()[:16]


def _scope_missing(item_type: str, scopes: set[str] | None) -> str | None:
    if item_type not in sw.NEEDS:
        return None
    return sw.missing_scope(item_type, scopes)


def _chosen(req: dict, listings: dict) -> tuple[list[dict], list[dict]]:
    """(the items Archive may act on, the ones left alone with why): outputs.json, the plan marker, the type."""
    ids = req.get("items")
    go, refused = life._targets(req["outputs"], ids, listings, None)
    here = str(req.get("workspace") or "").lower()
    keep = []
    for x in go:
        it = (listings.get(x.get("workspace") or "") or {}).get(x["id"]) or {}
        if here and str(x.get("workspace") or "").lower() != here:
            refused.append({**x, "why": "Recorded in another workspace than this data product's; Krusgraph leaves it alone."})
        elif not life._mark(it.get("description")):
            refused.append({**x, "why": NO_MARK, "no_marker": True})
        elif x["type"] in life.NEVER:
            refused.append({**x, "why": f"Krusgraph never archives a {x['type']}: that is where the data lives."})
        else:
            keep.append(x)
    return keep, refused


def plan(http, req: dict, listings: dict) -> dict:
    """The dry run of Archive: per item, what is read now and every request the real call sends. Only reads."""
    ws, product, scopes = req["workspace"], req["product"], req.get("scopes")
    go, refused = _chosen(req, listings)
    if len(go) > MAX_ITEMS:
        raise Refused(f"At most {MAX_ITEMS} items in one Archive; {len(go)} were chosen. Choose fewer above.")
    if go and scopes is not None and MOVE_SCOPE not in scopes:
        raise Refused(f"Your sign-in does not include {MOVE_SCOPE}, which Fabric's Move Item and Create Folder require. "
                      "Nothing was changed.", "consent", _consent_hint())
    folder = archive_folder(http, ws) if go else None
    fid = folder["id"] if folder else None
    calls_head = [] if folder or not go else [{"method": "POST", "url": f"{FABRIC}/v1/workspaces/{ws}/folders",
                                               "json": {"displayName": FOLDER}}]
    rows = []
    for x in go:
        it = get_item(http, ws, x["id"])
        if it is None:
            refused.append({**x, "why": "Already gone: Fabric does not give the item."})
            continue
        before = it.get("folderId") or None
        if fid and before and before.lower() == fid.lower():
            refused.append({**x, "why": f"Already in the folder {FOLDER}.", "archived": True})
            continue
        sch = schedules(http, ws, x)
        on_now = [s for s in sch if s["enabled"]]
        missing = _scope_missing(x["type"], scopes) if on_now else None
        if missing:
            refused.append({**x, "kind": "consent", "why": f"Its schedule stays on unless Krusgraph can switch it off, and your "
                            f"sign-in does not include {missing} ({sw.needs_words(x['type'])}); archive refused. Switch it "
                            "off in Fabric yourself, then archive."})
            continue
        calls = ([_definition_call(ws, x["id"]), _move_call(ws, x["id"], fid or NEW_FOLDER)]
                 + [_schedule_call(ws, x, s, sw.OFF) for s in on_now])
        words = (f"Save the definition of {x['name']}, move it into {FOLDER}"
                 + (f", switch off {len(on_now)} schedule(s)" if on_now else ", no schedule is on")
                 + "; delete nothing.")
        rows.append({**x, "folder_before": before, "schedules": [{"id": s["id"], "enabled": s["enabled"]} for s in sch],
                     "calls": calls, "words": words, "_sch": sch})
    token = _token("archive", product, rows, fid) if rows else None
    shown = [{k: v for k, v in r.items() if k != "_sch"} for r in rows]
    return {"scope": "archive", "dry_run": True, "product": product, "folder": folder or {"id": None, "name": FOLDER},
            "create_folder": bool(rows) and not folder, "calls_first": calls_head if rows else [],
            "steps": shown, "refused": refused, "confirm": token, "keeps": KEEPS, "preview": PREVIEW, "doc": MOVE_DOC,
            "words": (f"{len(rows)} item(s) would be archived into {FOLDER}"
                      + (f" (the folder is made first)" if rows and not folder else "")
                      + f". Type the data product's name, {product}, to confirm. Nothing is deleted."
                      if rows else "Nothing here can be archived."), "_rows": rows}


def _digest_parts(parts: list[dict]) -> str:
    raw = json.dumps([[p.get("path"), p.get("payload")] for p in parts or []], sort_keys=True)
    return "sha256:" + hashlib.sha256(raw.encode()).hexdigest()


def receipt_id(rec: dict) -> str:
    key = json.dumps([rec.get(k) for k in RECEIPT_FIELDS], sort_keys=True, default=str)
    return "arc-" + hashlib.sha256(key.encode()).hexdigest()[:16]


def _send(http, call: dict):
    kw = {"json": call["json"]} if call.get("json") is not None else {}
    return http(call["method"].lower(), call["url"], **kw)


def _check(req: dict, token: str | None, what: str):
    if not token:
        raise Refused(f"Nothing in this list can be {what}; nothing was changed.")
    if not req.get("confirm") or req["confirm"] != token:
        raise Refused("The list is not the one the dry run showed (or no dry run was confirmed). Nothing was changed; "
                      "run the dry run again.")
    if (req.get("typed_name") or "").strip() != req["product"]:
        raise Refused(f"Type the data product's name exactly ({req['product']}) to {what.rstrip('d')}. Nothing was changed.")


def archive(http, req: dict, listings: dict, read_definition) -> dict:
    """Archive (dry_run false): read again, check the confirm code and the typed name, then per item the four steps."""
    p = plan(http, req, listings)
    if req.get("dry_run", True):
        p.pop("_rows")
        return p
    _check(req, p["confirm"], "archived")
    ws, by, at = req["workspace"], req.get("by") or "", now()
    folder = p["folder"] if p["folder"].get("id") else None
    if folder is None:
        r = http("post", f"{FABRIC}/v1/workspaces/{ws}/folders", json={"displayName": FOLDER})
        if _status(r) in (200, 201) and _json(r).get("id"):
            folder = {"id": _json(r)["id"], "name": FOLDER}
        elif _status(r) == 409 or _code(r) == "FolderDisplayNameAlreadyInUse":
            folder = archive_folder(http, ws)
        if not folder:
            raise _folders_refusal(r, f"creating the folder {FOLDER}")
    results, receipts = [], []
    for row in p["_rows"]:
        item = {k: row.get(k) for k in ("id", "type", "name", "workspace", "output")}
        try:
            parts = read_definition(ws, row["id"]) or []
        except Exception as exc:  # noqa: BLE001 — no definition, no archive
            results.append({**item, "result": "failed", "why": f"Its definition could not be read ({exc}); nothing was "
                                                                 "changed for it."})
            continue
        r = http("post", f"{FABRIC}/v1/workspaces/{ws}/items/{row['id']}/move", json={"targetFolderId": folder["id"]})
        if _status(r) >= 400:
            why = (_folders_refusal(r, f"moving {row['name']}") if _status(r) in (401, 403) or _code(r) == "FolderNotFound"
                   else None)
            results.append({**item, "result": "failed", "http": _status(r),
                            "why": str(why) if why else f"Fabric refused the move (HTTP {_status(r)} {_code(r)}); nothing "
                                                       "was changed for it."})
            continue
        done, failed = [], []
        for s in [s for s in row["_sch"] if s["enabled"]]:
            rr = _send(http, _schedule_call(ws, row, s, sw.OFF))
            (done if _status(rr) < 400 else failed).append(s["id"])
        rec = {"action": "archive", "item": item, "folder_before": row["folder_before"], "archive_folder": folder,
               "schedules": [{"id": s["id"], "enabled": s["enabled"], "configuration": s.get("configuration"),
                              "switched_off": s["id"] in done} for s in row["_sch"]],
               "definition_digest": _digest_parts(parts), "at": at, "by": by}
        rec["receipt_id"] = receipt_id(rec)
        rec["definition"] = {"parts": [{"path": x.get("path"), "payload": x.get("payload"),
                                        "payloadType": x.get("payloadType", "InlineBase64")} for x in parts]}
        receipts.append(rec)
        results.append({**item, "result": "partial" if failed else "archived",
                        **({"why": f"Moved into {FOLDER}, but {len(failed)} schedule(s) could not be switched off; they "
                                   "still run. Switch them off in Fabric, or Restore."} if failed else {})})
    ok = sum(1 for x in results if x["result"] == "archived")
    p.pop("_rows")
    return {**p, "dry_run": False, "confirm": None, "folder": folder, "results": results, "receipts": receipts, "at": at,
            "by": by, "words": f"{ok} of {len(results)} item(s) archived into {FOLDER}; nothing was deleted."
            + (" The rest say why." if ok < len(results) else "")}


# ------------------------------------------------------------------ restore ------------------------------------------

def _valid_receipt(rec) -> bool:
    return (isinstance(rec, dict) and rec.get("action") == "archive" and isinstance(rec.get("item"), dict)
            and life.GUID.match(str(rec["item"].get("id") or "")) and rec.get("receipt_id") == receipt_id(rec)
            and isinstance(rec.get("archive_folder"), dict))


def plan_restore(http, req: dict, listings: dict) -> dict:
    ws, product = req["workspace"], req["product"]
    recs = req.get("receipts") or []
    if len(recs) > MAX_ITEMS:
        raise Refused(f"At most {MAX_ITEMS} receipts in one Restore.")
    rows, refused = [], []
    good = [r for r in recs if _valid_receipt(r)]
    refused += [{"id": (r.get("item") or {}).get("id") if isinstance(r, dict) else None,
                 "why": "Not a receipt Archive gave, or it was changed after; nothing is sent for it."}
                for r in recs if not _valid_receipt(r)]
    go, refused_t = _chosen({**req, "items": [r["item"]["id"].lower() for r in good]}, listings) if good else ([], [])
    refused += refused_t
    for rec in good:
        x = next((g for g in go if g["id"].lower() == rec["item"]["id"].lower()), None)
        if x is None:
            continue
        it = get_item(http, ws, x["id"])
        now_in = (it or {}).get("folderId") or None
        if it is None or not now_in or now_in.lower() != str(rec["archive_folder"].get("id") or "").lower():
            refused.append({**x, "why": f"Not in the folder {FOLDER} any more (moved in Fabric since); Restore leaves it alone."})
            continue
        back = rec.get("folder_before")
        moved_to_root = bool(back) and not folder_exists(http, ws, back)
        target = None if moved_to_root else back
        current = {s["id"]: s for s in schedules(http, ws, x)}
        turn_on = [s for s in rec.get("schedules") or [] if s.get("switched_off") and s["id"] in current
                   and not current[s["id"]]["enabled"]]
        calls = [_move_call(ws, x["id"], target)] + [_schedule_call(ws, x, s, sw.ON) for s in turn_on]
        rows.append({**x, "folder_back": target, "turn_on": [s["id"] for s in turn_on], "calls": calls,
                     "folder_before": now_in, "schedules": [[k, v["enabled"]] for k, v in sorted(current.items())],
                     "words": f"Move {x['name']} back to " + ("the top of the workspace" if not target else "its folder")
                     + (" (its folder is gone)" if moved_to_root else "")
                     + (f", switch {len(turn_on)} schedule(s) back on" if turn_on else "") + ".", "_turn": turn_on})
    token = _token("restore", product, rows, None) if rows else None
    return {"scope": "restore", "dry_run": True, "product": product, "steps": [{k: v for k, v in r.items() if k != "_turn"} for r in rows],
            "refused": refused, "confirm": token, "keeps": KEEPS,
            "words": (f"{len(rows)} item(s) would be restored. Type the data product's name, {product}, to confirm."
                      if rows else "Nothing here can be restored."), "_rows": rows}


def restore(http, req: dict, listings: dict) -> dict:
    p = plan_restore(http, req, listings)
    if req.get("dry_run", True):
        p.pop("_rows")
        return p
    _check(req, p["confirm"], "restored")
    ws, by, at = req["workspace"], req.get("by") or "", now()
    results = []
    for row in p["_rows"]:
        item = {k: row.get(k) for k in ("id", "type", "name", "workspace", "output")}
        r = _send(http, row["calls"][0])
        if _status(r) >= 400:
            results.append({**item, "result": "failed", "http": _status(r),
                            "why": f"Fabric refused the move back (HTTP {_status(r)} {_code(r)}); nothing was changed."})
            continue
        for s in row["_turn"]:
            _send(http, _schedule_call(ws, row, s, sw.ON))
        # read Fabric again: the folder, and each schedule that should be on
        it = get_item(http, ws, row["id"]) or {}
        folder_ok = (it.get("folderId") or None) == row["folder_back"]
        now_on = {s["id"]: s["enabled"] for s in schedules(http, ws, row)}
        sch_ok = all(now_on.get(s["id"]) for s in row["_turn"])
        results.append({**item, "result": "restored" if folder_ok and sch_ok else "mismatch",
                        "checked": {"folder": folder_ok, "schedules_on": sch_ok},
                        **({} if folder_ok and sch_ok else {"why": "Fabric, read again, does not match the receipt: "
                            + ("the item is not in its folder; " if not folder_ok else "")
                            + ("a schedule is still off; " if not sch_ok else "") + "check it in Fabric."})})
    ok = sum(1 for x in results if x["result"] == "restored")
    p.pop("_rows")
    return {**p, "dry_run": False, "confirm": None, "results": results, "at": at, "by": by,
            "restored": [x["id"] for x in results if x["result"] == "restored"],
            "words": f"{ok} of {len(results)} item(s) restored and read back from Fabric."}


def decode(parts: list[dict]) -> dict[str, str]:
    """{path: text} of a receipt's saved definition (for a person reading it)."""
    out = {}
    for p in parts or []:
        try:
            out[p.get("path")] = base64.b64decode(p.get("payload") or "").decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            out[p.get("path")] = "<binary>"
    return out
