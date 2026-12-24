"""FOLDER1: one workspace folder per Krusgraph item, holding every Fabric item its build creates.

The owner's design (18 December 2026, after a tester's suggestion): the Krusgraph item "Krusgraph1" builds into a folder
"Krusgraph1" at the top of the build's workspace; the semantic model, the report, the notebooks, the pipeline, the API
for GraphQL, the data agent, the App and a lakehouse Create makes go there. The Krusgraph item itself stays where it is.

Fabric REST, read on learn.microsoft.com on 18 December 2026:
  - Folders - Create Folder (core/folders/create-folder, preview): POST /v1/workspaces/{ws}/folders {displayName,
    parentFolderId?}; delegated scope Workspace.ReadWrite.All; Contributor or higher; errors FolderDisplayNameAlreadyInUse,
    InvalidFolderDisplayName, TooManyFolders, WorkspaceNotSupported.
  - Folders - List Folders (core/folders/list-folders, preview): GET /v1/workspaces/{ws}/folders?recursive=false (the root's
    own folders), paged by continuationUri; Workspace.Read.All or Workspace.ReadWrite.All; Viewer or higher.
  - Folders - Get Folder: GET /v1/workspaces/{ws}/folders/{folderId}; same read scopes.
  - Folder name requirements (fabric/fundamentals/workspaces-folders): no C0 or C1 control codes; no leading or trailing
    spaces; none of ~ " # . & * : < > ? / { | }; not a system-reserved name ($recycle.bin, recycled, recycler); at most
    255 characters; unique among the folders of one parent.
  - folderId on the create call: Create Item, Create Semantic Model, Create Report, Create GraphQLApi, Create Notebook,
    Create Data Pipeline, Create Data Agent, Create Lakehouse and Create App Backend all take "folderId (uuid): If not
    specified or null, the item is created with the workspace as its folder". Create Ontology does NOT list folderId,
    so the ontology stays at the workspace root (Items - Move Item would move it, but it needs Workspace.ReadWrite.All
    and moves an item after the fact; Create moves nothing. Only Archive, archive.py, behind KRUSGRAPH_ARCHIVE, moves an
    item: into the folder _Archive and back).

The permission: since 18 December 2026 (owner's approval in chat) the workload's own Entra app asks for
Workspace.ReadWrite.All (access.WORKLOAD_ONLY), used here only to create the folder; the hosted MCP app does not ask for it
(access.NOT_REQUESTED). A token without it (an organisation that consented before that date and has not consented
again) still finds and reuses a folder of the right name (listing needs only Workspace.Read.All); when there is none the
step is skipped with a reason (kind consent) and the items go to the workspace root as before. Nothing here moves,
renames or deletes anything.

The folder id is set for the duration of one build (use()); with_folder() adds it to a create body. Unset (every MCP
tool call, the guided chat, the editor's other routes), nothing changes.
"""
from __future__ import annotations

from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

import contextlib
import contextvars
import re
import threading

FABRIC = "https://api.fabric.microsoft.com"
CREATE_SCOPE = "Workspace.ReadWrite.All"
CREATE_DOC = "https://learn.microsoft.com/rest/api/fabric/core/folders/create-folder"
NAME_DOC = "https://learn.microsoft.com/fabric/fundamentals/workspaces-folders#folder-name-requirements"
NAME_MAX = 255
FALLBACK_NAME = "Krusgraph"
# Item types whose create call takes no folderId (Create Ontology, read 18 December 2026): created at the root.
NO_FOLDER_ID = frozenset({"Ontology"})
NOT_IN_FOLDER = ("Fabric's Create Ontology call takes no folder, so the ontology is created at the top of the workspace; "
                 "you can move it into the folder in Fabric yourself.")
NAME_RULE = ("The folder is named after this Krusgraph item, made fit for Fabric's folder names: control characters "
             "removed, each of ~ \" # . & * : < > ? / { | } replaced by _, spaces trimmed, at most 255 characters, and "
             "a reserved name ($recycle.bin, recycled, recycler) or an empty one gets 'Krusgraph' in front.")

_BAD_CHARS = re.compile(r'[~"#.&*:<>?/{|}]')
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_RESERVED = {"$recycle.bin", "recycled", "recycler"}
_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

_FOLDER: contextvars.ContextVar = contextvars.ContextVar("krusgraph_build_folder", default=None)
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def folder_name(raw) -> str:
    """The Krusgraph item's display name as a valid Fabric folder name (NAME_RULE)."""
    name = _CONTROL.sub("", str(raw or ""))
    name = _BAD_CHARS.sub("_", name).strip()
    name = name[:NAME_MAX].strip()
    if not name:
        return FALLBACK_NAME
    if name.lower() in _RESERVED:
        name = f"{FALLBACK_NAME} {name}"
    return name


def valid_id(v) -> bool:
    return isinstance(v, str) and bool(_GUID.match(v))


class BuildFolder:
    """The folder of one Create step, found or made on the step's first item create (not before: a step that only finds
    what is already built makes no empty folder). Thread-safe; resolved once per step."""

    def __init__(self, ws: str, item_name, stored_id, headers: dict, scopes: set[str] | None, log=None):
        self.ws, self.item_name, self.stored_id, self.headers, self.scopes, self.log = ws, item_name, stored_id, headers, scopes, log
        self.result: dict | None = None
        self._lock = threading.Lock()

    def id(self) -> str | None:
        with self._lock:
            if self.result is None:
                self.result = ensure(self.ws, self.item_name, self.stored_id, self.headers, self.scopes, self.log)
            return self.result.get("id")


@contextlib.contextmanager
def use(folder):
    """Inside the block, every create body that with_folder() sees gets this folder: an id, a BuildFolder (resolved on the
    first create), or None (the workspace root, as before)."""
    token = _FOLDER.set(folder)
    try:
        yield
    finally:
        _FOLDER.reset(token)


def with_folder(body: dict, item_type: str = "") -> dict:
    """The create body with folderId when a build's folder is set and the item type takes one; else the body as it is.
    A folder that cannot be found or made leaves the body as it is: the item goes to the workspace root."""
    f = _FOLDER.get()
    if f is None or item_type in NO_FOLDER_ID or not isinstance(body, dict) or body.get("folderId"):
        return body
    fid = f.id() if isinstance(f, BuildFolder) else f
    return {**body, "folderId": fid} if fid else body


# ------------------------------------------------------------------ reading and creating the folder ------------------

def _send(method: str, url: str, headers: dict, write: bool, **kw):
    from .deploy import send
    return send(method, url, headers, write=write, timeout=30, **kw)


def _json(r) -> dict:
    try:
        body = r.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def root_folders(ws: str, headers: dict) -> list[dict]:
    """The folders at the top of the workspace (List Folders, recursive=false), every page."""
    out, url = [], f"{FABRIC}/v1/workspaces/{ws}/folders?recursive=false"
    while url:
        r = _send("get", url, headers, False)
        if getattr(r, "status_code", 200) >= 400:
            raise _HttpError(r.status_code, getattr(r, "text", ""))
        body = _json(r)
        out += [f for f in body.get("value") or [] if isinstance(f, dict) and not f.get("parentFolderId")]
        url = _next_page(body, url)
    return out


def folder_by_id(ws: str, folder_id: str, headers: dict) -> dict | None:
    """The stored folder when it still exists in this workspace (Get Folder); None on 404 (deleted, or another workspace)."""
    r = _send("get", f"{FABRIC}/v1/workspaces/{ws}/folders/{folder_id}", headers, False)
    code = getattr(r, "status_code", 200)
    if code in (400, 404):
        return None
    if code >= 400:
        raise _HttpError(code, getattr(r, "text", ""))
    body = _json(r)
    return body if body.get("id") else None


def same_name(found: list[dict], name: str) -> dict | None:
    """FOLD2: after Fabric answered FolderDisplayNameAlreadyInUse, the folder it means: the one of exactly this name, else
    the one whose name differs only in letter case (Learn's name rules say a name is unique in its parent but not whether
    case counts; Fabric's own refusal says the name is taken, so that folder is the item's folder, never a second one)."""
    exact = next((f for f in found if f.get("displayName") == name), None)
    if exact:
        return exact
    folded = name.casefold()
    return next((f for f in found if str(f.get("displayName") or "").casefold() == folded), None)


class _HttpError(Exception):
    def __init__(self, status: int, text: str):
        super().__init__(f"HTTP {status}")
        self.status, self.text = status, text


def _words(action: str, name: str) -> str:
    return {"reuse": f"Create puts the items in the folder {name} (exists).",
            "create": f"Create makes the folder {name} and puts the items in it.",
            "created": f"Made the folder {name}; the items are in it.",
            "reused": f"The items are in the folder {name}."}[action]


def _root(name: str, reason: dict) -> dict:
    """No folder: the items go to the workspace root, as before, and why in plain words."""
    return {"name": name, "id": None, "action": "root", "error": reason.get("error", ""), "kind": reason.get("kind", ""),
            "hint": reason.get("hint", ""),
            "words": f"The items go to the top of the workspace, not to a folder {name}: {reason.get('error', '')}".strip()}


def _no_scope(name: str) -> dict:
    return _root(name, {"error": f"Your sign-in does not include {CREATE_SCOPE}, which Fabric requires to create a folder. "
                                 "The Krusgraph workload app asks for it since 18 December 2026; your organisation's admin "
                                 "consent does not include it yet.",
                        "kind": "consent",
                        "hint": f"An Entra administrator grants admin consent for the Krusgraph workload app again, then you "
                                f"reload the Fabric tab. Or create a folder named {name} at the top of the workspace in "
                                f"Fabric; the next Create finds it by name and puts the items in it. ({CREATE_DOC})"})


def _http_reason(status: int, text: str, what: str) -> dict:
    from .errors import classify_http
    return classify_http(status, text, what)


def plan(ws: str, item_name, stored_id, headers: dict, scopes: set[str] | None) -> dict:
    """What Create will do, read only: reuse the stored folder, or one of the name at the root, or create it (when the
    sign-in may), or go to the root with the reason. Never writes."""
    name = folder_name(item_name)
    try:
        if valid_id(stored_id):
            got = folder_by_id(ws, stored_id, headers)
            if got:
                shown = got.get("displayName") or name           # renamed in Fabric (or the item renamed): the id decides
                return {"name": shown, "id": got["id"], "action": "reuse", "how": "stored_id", "words": _words("reuse", shown)}
        hit = next((f for f in root_folders(ws, headers) if f.get("displayName") == name), None)
    except _HttpError as e:
        return _root(name, _http_reason(e.status, e.text, "reading the workspace's folders"))
    except Exception as exc:                                   # noqa: BLE001 — network: the build goes on at the root
        from .errors import explain
        return _root(name, explain(exc, "reading the workspace's folders"))
    if hit:
        return {"name": name, "id": hit["id"], "action": "reuse", "how": "name", "words": _words("reuse", name)}
    if scopes is not None and CREATE_SCOPE not in scopes:
        return _no_scope(name)
    return {"name": name, "id": None, "action": "create", "words": _words("create", name), "rule": NAME_RULE}


def ensure(ws: str, item_name, stored_id, headers: dict, scopes: set[str] | None, log=None) -> dict:
    """Find or create the folder for one Create step. Never a second folder of the same name: one lock per workspace and
    name in this process, and Fabric's own FolderDisplayNameAlreadyInUse answered by reading the folders again."""
    log = log or (lambda *a, **k: None)
    name = folder_name(item_name)
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(f"{ws.lower()}/{name.lower()}", threading.Lock())
    with lock:
        p = plan(ws, item_name, stored_id, headers, scopes)
        if p["action"] == "reuse":
            log("folder_reused", folder_id=p["id"], how=p.get("how"))
            return {**p, "action": "reused", "words": _words("reused", p["name"])}
        if p["action"] != "create":
            log("folder_skipped", kind=p.get("kind"))
            return p
        try:
            r = _send("post", f"{FABRIC}/v1/workspaces/{ws}/folders", headers, True, json={"displayName": name})
        except Exception as exc:                               # noqa: BLE001
            from .errors import explain
            log("folder_skipped", kind="network")
            return _root(name, explain(exc, f"creating the folder {name!r}"))
        code, text = getattr(r, "status_code", 0), getattr(r, "text", "")
        if code in (200, 201) and _json(r).get("id"):
            fid = _json(r)["id"]
            log("folder_created", folder_id=fid)
            return {"name": name, "id": fid, "action": "created", "how": "created", "words": _words("created", name)}
        if code == 409 or "FolderDisplayNameAlreadyInUse" in str(text):   # made meanwhile: that one is used
            try:
                hit = same_name(root_folders(ws, headers), name)
            except Exception:                                  # noqa: BLE001
                hit = None
            if hit:
                log("folder_reused", folder_id=hit["id"], how="name_after_conflict")
                return {"name": name, "id": hit["id"], "action": "reused", "how": "name", "words": _words("reused", name)}
        reason = _http_reason(code, text, f"creating the folder {name!r}")
        if code in (401, 403):                                 # the permission or the workspace role: a folder made by hand works
            reason["hint"] = (f"{reason.get('hint', '')} Creating a folder needs {CREATE_SCOPE} and Contributor on the "
                              f"workspace; or create a folder named {name} at the top of the workspace in Fabric, and the "
                              f"next Create puts the items in it.").strip()
        log("folder_skipped", kind=str(reason.get("kind") or f"http_{code}"))
        return _root(name, reason)
