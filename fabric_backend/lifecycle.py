"""Round LC2 (20 December 2026): the Lifecycle view's record in /app (docs/LIFECYCLE-DESIGN.md sections 4 to 6,
docs/PIPELINE-CARE.md "The Lifecycle view").

The caretaker (guided_care.py) finds the pipeline's code issues by rules CC1 to CC9 (care_code.py) each time the person
reads a report. This module keeps what the person decided about them, so that it outlives the session:

  approve   the update in place's Create was confirmed for these proposals (guided_build.confirm), with the person's
            reason, and a version of each notebook the update rewrites: before (read from Fabric just before the
            write) and after (the code the update sends)
  reject    the person's reason; the same proposal (same rule, class and object) with the same evidence is not proposed
            again; when the evidence changes (another Fabric text, another type, another column), it is open again
  undo      a version "before" was written back to its notebooks, after its own dry run and confirm

Each entry carries who (the signed-in person's display name and Entra object id, as the session holds them), when (UTC),
the rule and class of each proposal, and its evidence fingerprint. Whether a fix held is not written: it is read each
time from the approval's time and Fabric's run history of the pipeline (held()), so it outlives the session with the
approval and is never said before a run since then succeeded.

Where it is kept (the storage decision, docs/LIFECYCLE-DESIGN.md "Where the Lifecycle record is kept"): in the customer's
own Fabric, as JSON files in the Files area of the lakehouse that holds the product's health table, under
Files/krusgraph/lifecycle/<product key>/ (log/ one file per entry, versions/ one file per version), written with the
person's own on-behalf-of token for OneLake (the Azure Storage audience, as csn_onelake.py reads CSN files). Krusgraph's
server keeps no copy. An entry is written only after a confirm: the Create dialog, the Reject dialog or the Undo dialog;
reading a report or the view writes nothing. Files are created once and never overwritten (If-None-Match: *), and nothing
is ever deleted.

When it cannot be written there (the app lacks the delegated permission Azure Storage user_impersonation, which the
operator may not have granted; the person has no write access to the lakehouse's Files; the lakehouse is not found),
the record is kept in this server's memory for this session only (SessionLog), and the view says so with the reason and,
for a missing consent, the permission an administrator grants, the way the app says kind consent elsewhere.

OneLake's DFS calls (ADLS Gen2 "Path - List", "Path - Read", "Path - Create" and "Path - Update" with append and flush)
are the documented ones (learn.microsoft.com/fabric/onelake/onelake-access-api). Not run against OneLake in this round:
tests/test_lc2_lifecycle.py uses an in-memory OneLake.

No AI model; nothing here runs on a schedule.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from urllib.parse import quote

HOST = "onelake.dfs.fabric.microsoft.com"
DIR = "Files/krusgraph/lifecycle"
DELEGATED = "Azure Storage: user_impersonation"
TIMEOUT = 15
MAX_EVENTS = 100                  # newest entries read per product
MAX_FILE_BYTES = 4 * 1024 * 1024
REASON_MAX = 300
MAX_DIFF_LINES = 160
KINDS = ("approve", "reject", "undo", "fix", "fix_undo")     # FIX1: a guided fix and its Undo (care_fix.py)
STATES = ("open", "approved", "rejected", "undone")
STATE_WORDS = {"open": "Open", "approved": "Approved", "rejected": "Rejected", "undone": "Undone"}
SESSION_TTL = 2 * 3600
_VID = re.compile(r"^v-[0-9a-f]{12}$")
_EID = re.compile(r"^ev-[0-9a-f]{12}$")


def now() -> str:
    """UTC with milliseconds, so two entries of the same second keep their order in the record (and in file names)."""
    t = datetime.now(timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _h(*parts) -> str:
    return hashlib.sha256(json.dumps([str(p) for p in parts]).encode()).hexdigest()


_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _key(workspace, source, schema) -> str:
    return "dp-" + _h(*(str(x or "").lower() for x in (workspace, source, schema)))[:16]


def key_of(p: dict) -> str:
    """The data product's key: a digest of its source (workspace, source, schema), the same in every session.
    LC3: the workspace is its id. A product built in an /app session names its workspace by name, and the same source
    built as a Krusgraph item by id; resolve_workspace finds the id for a name once, so both keep one record. When the
    name cannot be resolved (Fabric did not answer), the name is used, as in round LC2."""
    c = p.get("c") or {}
    ws = (p.get("ws_ids") or {}).get("id") or c.get("workspace")
    return _key(ws, c.get("source"), c.get("schema"))


def old_keys(p: dict) -> list[str]:
    """LC3: the keys round LC2 may have written this product's record under: its workspace's name in place of its id.
    They are read, never written (Book.events, Book.version)."""
    c = p.get("c") or {}
    ids = p.get("ws_ids") or {}
    new = key_of(p)
    out = []
    for name in (ids.get("name"), c.get("workspace")):
        if name and not _GUID.match(str(name)):
            k = _key(name, c.get("source"), c.get("schema"))
            if k != new and k not in out:
                out.append(k)
    return out


def resolve_workspace(p: dict) -> None:
    """LC3: the id and the name of the product's source workspace, kept on the product (p["ws_ids"]) so key_of uses the
    id. Call inside server.workload_tokens. The workspaces the person can see are listed once: an id there (or any
    GUID) keeps its name for the old key; a name is looked up (server._workspace_id). Reads only; never raises: a
    failed lookup is tried again next time, and the key is the name's meanwhile."""
    from . import server
    if (p.get("ws_ids") or {}).get("id"):
        return
    ws = str((p.get("c") or {}).get("workspace") or "").strip()
    if not ws:
        return
    try:
        headers = server._headers(None)
        listed = server._workspaces(headers)
        hit = next((w for w in listed if str(w.get("id") or "").lower() == ws.lower()), None)
        if hit is not None or _GUID.match(ws):                  # an id: its name for the old key
            p["ws_ids"] = {"id": ws.lower(), "name": str((hit or {}).get("name") or (hit or {}).get("displayName") or "")}
        else:                                                   # a name: its id (one workspace of that name)
            p["ws_ids"] = {"id": str(server._workspace_id(ws, headers)).lower(), "name": ws}
    except Exception:                                           # noqa: BLE001 — tried again next time; key_of
        pass                                                    # uses the workspace as named meanwhile


def proposal_of(key: str, issue: dict) -> dict:
    """A proposal's id (its rule, class and object in this product) and its evidence fingerprint (what the rule read:
    its words and Fabric's text). A rejection holds while the fingerprint is the same."""
    pid = "pr-" + _h(key, issue.get("rule"), issue.get("class"), str(issue.get("object") or "").lower())[:12]
    ev = _h(issue.get("rule"), issue.get("class"), issue.get("what"), issue.get("fabric_says") or "")[:16]
    return {"id": pid, "evidence": ev}


def proposals(key: str, issues: list[dict]) -> list[dict]:
    """The code issues as proposals: their id, evidence and what is kept of them in the record."""
    out = []
    for i in issues or []:
        ids = proposal_of(key, i)
        out.append({**ids, **{k: i[k] for k in ("rule", "class", "object", "severity", "what", "fabric_says", "fix",
                                                 "fix_words", "person") if k in i}})
    return out


def policy_of(cls: str) -> str:
    """The issue catalogue's policy for the class at level 0 (issue_catalogue.CLASSES)."""
    from .issue_catalogue import BY_ID
    c = BY_ID.get(str(cls))
    return f"{c['policy']}; at level 0 Krusgraph {c['levels'][0]}s" if c else ""


# ------------------------------------------------------------------ the two places it is kept -------------------------

class NotStored(Exception):
    """OneLake refused or did not answer; `kind` is consent, denied, missing or error."""

    def __init__(self, kind: str, why: str) -> None:
        super().__init__(why)
        self.kind, self.why = kind, why


def _send(method: str, url: str, headers: dict | None = None, data: bytes | None = None, timeout: int = TIMEOUT):
    """The one network call to OneLake; tests replace it (tests/conftest.py, tests/test_lc2_lifecycle.py)."""
    import requests
    return requests.request(method, url, headers=headers, data=data, timeout=timeout)


class OneLakeLog:
    """The record in the lakehouse's Files: Files/krusgraph/lifecycle/<key>/log/<at>-<id>.json and versions/<id>.json.
    Each file is created once (If-None-Match: *); nothing is overwritten or deleted."""

    stored = "fabric"

    def __init__(self, workspace_id: str, item_id: str, token: str, key: str, line: str) -> None:
        self.ws, self.item, self._token, self.key, self.line = workspace_id, item_id, token, key, line

    def _headers(self, **more) -> dict:
        return {"Authorization": f"Bearer {self._token}", "x-ms-version": "2023-11-03", **more}

    def _url(self, path: str) -> str:
        return f"https://{HOST}/{quote(self.ws, safe='')}/{quote(self.item, safe='')}/{quote(path, safe='/')}"

    @staticmethod
    def _check(r, what: str) -> None:
        code = int(getattr(r, "status_code", 0) or 0)
        if code in (401, 403):
            raise NotStored("denied", f"OneLake refused to {what} (HTTP {code}): the sign-in lacks write access to the "
                                      f"lakehouse's Files, or the app lacks the delegated permission {DELEGATED}")
        if code == 404:
            raise NotStored("missing", f"not found in the lakehouse ({what})")
        if code >= 400 or code == 0:
            raise NotStored("error", f"OneLake answered HTTP {code} ({what})")

    def _folder(self, sub: str) -> str:
        return f"{DIR}/{self.key}/{sub}"

    def _list(self, sub: str) -> list[str]:
        url = (f"https://{HOST}/{quote(self.ws, safe='')}?resource=filesystem&recursive=false"
               f"&directory={quote(f'{self.item}/{self._folder(sub)}', safe='/')}")
        r = _send("GET", url, self._headers())
        if int(getattr(r, "status_code", 0) or 0) == 404:
            return []                                           # no folder yet: nothing recorded
        self._check(r, "list the lifecycle log")
        prefix = f"{self.item}/"
        names = []
        for x in (r.json() or {}).get("paths") or []:
            name = str(x.get("name") or "")
            name = name[len(prefix):] if name.startswith(prefix) else name
            if str(x.get("isDirectory", "false")).lower() != "true" and name.endswith(".json"):
                names.append(name)
        return sorted(names)

    def _read(self, path: str) -> dict | None:
        r = _send("GET", self._url(path), self._headers())
        self._check(r, "read the lifecycle log")
        body = getattr(r, "content", b"") or b""
        if len(body) > MAX_FILE_BYTES:
            return None
        try:
            got = json.loads(body.decode("utf-8"))
        except ValueError:
            return None
        return got if isinstance(got, dict) else None

    def _write(self, path: str, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
        url = self._url(path)
        r = _send("PUT", url + "?resource=file", self._headers(**{"If-None-Match": "*", "Content-Length": "0"}))
        self._check(r, "create a file in the lifecycle log")
        r = _send("PATCH", url + "?action=append&position=0",
                  self._headers(**{"Content-Type": "application/octet-stream", "Content-Length": str(len(body))}), body)
        self._check(r, "write the lifecycle log")
        r = _send("PATCH", url + f"?action=flush&position={len(body)}", self._headers(**{"Content-Length": "0"}))
        self._check(r, "write the lifecycle log")

    def events(self) -> list[dict]:
        out = []
        for name in self._list("log")[-MAX_EVENTS:]:
            got = self._read(name)
            if got and got.get("kind") in KINDS and _EID.match(str(got.get("id") or "")):
                out.append(got)
        return sorted(out, key=lambda e: (str(e.get("at")), str(e.get("id"))))

    def append(self, event: dict) -> None:
        self._write(f"{self._folder('log')}/{event['at'].replace(':', '')}-{event['id']}.json", event)

    def put_version(self, version: dict) -> None:
        self._write(f"{self._folder('versions')}/{version['id']}.json", version)

    def version(self, vid: str) -> dict | None:
        if not _VID.match(str(vid or "")):
            return None
        try:
            return self._read(f"{self._folder('versions')}/{vid}.json")
        except NotStored as e:
            if e.kind == "missing":
                return None
            raise


_SESSION: dict = {}
_LOCK = threading.Lock()


class SessionLog:
    """The record in this server's memory, for this session only (SESSION_TTL): used when OneLake cannot be written."""

    stored = "session"

    def __init__(self, sid: str, key: str) -> None:
        self.sid, self.key, self.line = sid, key, "this session only, in Krusgraph's server memory"
        with _LOCK:
            for k in [k for k, v in _SESSION.items() if v["until"] < time.time()]:
                _SESSION.pop(k, None)
            self._box = _SESSION.setdefault((sid, key), {"until": time.time() + SESSION_TTL, "events": [], "versions": {}})

    def events(self) -> list[dict]:
        with _LOCK:
            return [dict(e) for e in self._box["events"]]

    def append(self, event: dict) -> None:
        with _LOCK:
            self._box["events"].append(dict(event))

    def put_version(self, version: dict) -> None:
        with _LOCK:
            self._box["versions"][version["id"]] = dict(version)

    def version(self, vid: str) -> dict | None:
        with _LOCK:
            v = self._box["versions"].get(vid)
        return dict(v) if v else None


def clear() -> None:
    with _LOCK:
        _SESSION.clear()


class Book:
    """The record of one data product: in the lakehouse when it can be written there, else for this session. Once a
    read or write in the lakehouse fails, this book uses the session record and says why (`where`).
    LC3: `old` are the record's folders under an earlier key (old_keys): their entries and versions are read with the
    rest, each proposal's id made again under the product's key now; nothing is ever written there."""

    def __init__(self, primary, session: SessionLog, where: dict, old=()) -> None:
        self.primary, self.session, self.where, self.old = primary, session, where, list(old)

    @property
    def log(self):
        return self.primary or self.session

    def _fail(self, e: NotStored) -> None:
        self.where = {**fallback_words(e.kind, e.why), "tried": self.where.get("line")}
        self.primary = None

    def events(self) -> list[dict]:
        if self.primary is not None:
            try:
                got = self.primary.events()
            except NotStored as e:
                self._fail(e)
            else:
                seen = {e["id"] for e in got}
                moved = 0
                for log in self.old:
                    try:
                        more = log.events()
                    except NotStored:                           # an old folder not read hides nothing of the new one
                        continue
                    for e in more:
                        if e["id"] not in seen:
                            seen.add(e["id"])
                            got.append(moved_entry(e, self.primary.key))
                            moved += 1
                if moved:
                    self.where = {**self.where, "old": (
                        f"Also read: {moved} entr{'y' if moved == 1 else 'ies'} kept under the earlier key of this data "
                        f"product ({', '.join(x.key for x in self.old)}, from its workspace's name). New entries go under "
                        f"{self.primary.key} only; nothing under the earlier key is changed.")}
                got.sort(key=lambda e: (str(e.get("at")), str(e.get("id"))))
                return got + [e for e in self.session.events() if e.get("kept_here")]
        return self.session.events()

    def write(self, event: dict, versions: list[dict] = ()) -> None:
        """Versions first, then the entry that names them; never raises for what OneLake answers."""
        if self.primary is not None:
            try:
                for v in versions:
                    self.primary.put_version(v)
                self.primary.append(event)
                return
            except NotStored as e:
                self._fail(e)
        for v in versions:
            self.session.put_version(v)
        self.session.append({**event, "kept_here": True})

    def version(self, vid: str) -> dict | None:
        got = self.session.version(vid)
        if got or self.primary is None:
            return got
        try:
            got = self.primary.version(vid)
        except NotStored as e:
            self._fail(e)
            return None
        for log in self.old if got is None else ():
            try:
                got = log.version(vid)
            except NotStored:
                continue
            if got:
                break
        return got


def moved_entry(e: dict, key: str) -> dict:
    """LC3: an entry kept under an earlier key, its proposals' ids made again under `key` (a proposal's id is its rule,
    class and object in the product, so it is the same proposal), marked as read from there."""
    out = {**e, "old_key": True}
    out["proposals"] = [{**x, "id": proposal_of(key, x)["id"]} for x in e.get("proposals") or [] if isinstance(x, dict)]
    return out


def fallback_words(kind: str, why: str, consent: dict | None = None) -> dict:
    out = {"stored": "session", "line": "this session only",
           "words": [f"Not kept in your Fabric: {why}.",
                     "Krusgraph keeps this record in its server's memory for this session only; it is gone when you close "
                     "/app or after two hours."]}
    if kind in ("consent", "denied"):
        out["consent"] = consent or {"error": f"Keeping the record in the lakehouse needs the delegated permission {DELEGATED} "
                                              "for Krusgraph's app and write access to the lakehouse's Files for you.",
                                     "hint": "An administrator of your Microsoft Entra organisation grants the permission "
                                             "once (admin consent); a workspace admin gives you the Contributor role or "
                                             "write access to the lakehouse's Files.",
                                     "scope": DELEGATED}
    return out


def open_book(tokens, sid: str, p: dict) -> Book:
    """The record of data product `p`: the lakehouse of its health table, as the person, else this session's memory."""
    from . import server
    from .errors import explain
    with server.workload_tokens(tokens):
        resolve_workspace(p)                                    # LC3: the key by the workspace's id
    key = key_of(p)
    session = SessionLog(sid, key)
    h = p.get("health") or {}
    ws_hint, lh_hint = str(h.get("workspace") or ""), str(h.get("source") or "")
    try:
        with server.workload_tokens(tokens):
            headers = server._headers(None)
            ws = str(server._workspace_id(ws_hint, headers))
            listed = [i for i in server._workspace_items(ws, headers) if i.get("type") == "Lakehouse"]
        lh = next((i for i in listed if str(i.get("id") or "").lower() == lh_hint.lower()
                   or str(i.get("displayName") or "").lower() == lh_hint.lower()), None)
        if lh is None:
            return Book(None, session, fallback_words("missing", f"the lakehouse of the health table ({lh_hint}) is not "
                                                                 "listed in its workspace"))
        token = tokens.onelake() if hasattr(tokens, "onelake") else None
        if not token:
            return Book(None, session, fallback_words("consent", "no OneLake sign-in is available here"))
    except Exception as exc:                                    # noqa: BLE001 — said, never hidden
        got = explain(exc, "signing in to OneLake")
        kind = "consent" if got.get("kind") == "consent" else "error"
        consent = ({"error": str(got.get("error") or "")[:300], "hint": str(got.get("hint") or "")[:300], "scope": DELEGATED}
                   if kind == "consent" else None)
        return Book(None, session, fallback_words(kind, str(got.get("error") or type(exc).__name__)[:200].rstrip("."), consent))
    name = str(lh.get("displayName") or lh_hint)
    line = f"{name} › {DIR}/{key}"
    where = {"stored": "fabric", "line": line, "lakehouse": name,
             "words": [f"Kept in your Fabric: the Files of the lakehouse {name}, next to the health table, under {DIR}/{key}.",
                       "Written with your own sign-in, only after you confirm; nothing there is overwritten or deleted."]}
    old = [OneLakeLog(ws, str(lh["id"]), token, k, f"{name} › {DIR}/{k}") for k in old_keys(p)]
    return Book(OneLakeLog(ws, str(lh["id"]), token, key, line), session, where, old)


# ------------------------------------------------------------------ entries ---------------------------------------

def _who(actor: dict | None) -> dict:
    a = actor or {}
    return {"name": str(a.get("name") or "")[:120], "oid": str(a.get("oid") or "")[:64]}


def entry(kind: str, actor: dict | None, props: list[dict], reason: str = "", **more) -> dict:
    keep = ("id", "evidence", "rule", "class", "object", "severity", "what", "fabric_says")
    return {"v": 1, "id": "ev-" + secrets.token_hex(6), "at": now(), "kind": kind, "who": _who(actor),
            "proposals": [{k: x[k] for k in keep if k in x} for x in props or []],
            "rules": sorted({str(x.get("rule")) for x in props or [] if x.get("rule")}),
            "reason": " ".join(str(reason or "").split())[:REASON_MAX], **more}


def version(kind: str, approval: str, notebooks: dict) -> dict:
    """{name: {"content": notebook-content.py, "item_id", "workspace"}} as one version."""
    return {"v": 1, "id": "v-" + secrets.token_hex(6), "at": now(), "kind": kind, "approval": approval,
            "notebooks": {str(n): dict(x) for n, x in sorted((notebooks or {}).items())}}


def clean_reason(text) -> str:
    return " ".join(str(text or "").split())[:REASON_MAX]


# ------------------------------------------------------------------ what the record says --------------------------

def states(events: list[dict], current: list[dict]) -> list[dict]:
    """Every proposal over time: the current report's (open unless decided for the same evidence) and every one the
    record names, each with its state, the entries about it, and the approval it was undone from. Newest first."""
    by: dict[str, dict] = {}
    approvals = {e["id"]: e for e in events if e.get("kind") == "approve"}
    undone = {str(e.get("change")): e for e in events if e.get("kind") == "undo"}
    for e in events:
        for x in e.get("proposals") or []:
            pid = str(x.get("id") or "")
            if not pid:
                continue
            row = by.setdefault(pid, {**x, "entries": []})
            row.update({k: v for k, v in x.items() if v})
            row["entries"].append(e["id"])
            if e["kind"] == "approve":
                row.update(state="approved", decided=e, evidence_decided=x.get("evidence"))
            elif e["kind"] == "reject":
                row.update(state="rejected", decided=e, evidence_decided=x.get("evidence"))
            elif e["kind"] == "undo" and str(e.get("change")) in approvals:
                row.update(state="undone", decided=e, evidence_decided=x.get("evidence"))
    for pid, row in by.items():                                   # an approval undone later is undone
        if row.get("state") == "approved" and row["decided"]["id"] in undone:
            row.update(state="undone", decided=undone[row["decided"]["id"]])
    out = []
    seen = set()
    for x in current or []:
        row = by.get(x["id"])
        cur = {**(row or {}), **x, "current": True}
        if row is None or row.get("state") == "undone":
            cur["state"] = "open"
            if row:
                cur["was"] = "undone"
        elif row.get("state") == "rejected" and row.get("evidence_decided") != x["evidence"]:
            cur["state"], cur["came_back"] = "open", True
        out.append(cur)
        seen.add(x["id"])
    for pid, row in by.items():
        if pid not in seen:
            out.append({**row, "current": False})
    opened = [r for r in out if r.get("state") == "open"]
    rest = sorted([r for r in out if r.get("state") != "open"], key=lambda r: str((r.get("decided") or {}).get("at") or ""),
                  reverse=True)
    return opened + rest


def rejected(events: list[dict]) -> dict:
    """{proposal id: evidence} of the proposals rejected and not since approved: kept out while the evidence is the same."""
    rows = states(events, [])
    return {r["id"]: r.get("evidence_decided") for r in rows if r.get("state") == "rejected"}


def last_approval(events: list[dict]) -> dict | None:
    """The newest approval not undone, for "did the fix hold"."""
    undone = {str(e.get("change")) for e in events if e.get("kind") == "undo"}
    got = [e for e in events if e.get("kind") == "approve" and e["id"] not in undone]
    return got[-1] if got else None


def first_run_after(at: str, runs: list[dict]) -> dict | None:
    """The first run of the pipeline that started at or after `at` (UTC): the run that says whether a fix held. A
    finished one is preferred; else the newest one (running, or older than `at`)."""
    a = str(at or "")[:19]
    after = sorted([r for r in runs or [] if str(r.get("startTimeUtc") or "")[:19] >= a],
                   key=lambda r: str(r.get("startTimeUtc")))
    done = [r for r in after if r.get("status") in ("Completed", "Failed", "Cancelled")]
    if done:
        return done[0]
    if after:
        return after[-1]
    return (runs or [None])[0]


def held(approval: dict | None, runs: list[dict]) -> list[str]:
    """care_code.held for an approval in the record, read against the first run since it."""
    from . import care_code as CC
    if not approval:
        return []
    rec = {"at": str(approval.get("at") or "")[:19], "rules": approval.get("rules") or []}
    return CC.held(rec, first_run_after(rec["at"], runs))


def held_word(lines: list[str]) -> str:
    text = " ".join(lines or [])
    if "the fix held" in text:
        return "held"
    if "did not hold" in text:
        return "did not hold"
    return "not known yet"


# ------------------------------------------------------------------ versions and their diffs ----------------------

def code_lines(source: str) -> list[str]:
    from .verify_build import _code_lines
    return _code_lines(source or "")


def diff(name: str, old: str | None, new: str | None, old_label: str, new_label: str) -> dict:
    """One notebook's code from one version to another, as care_code.notebook_change draws it (markers left out)."""
    if old is None and new is None:
        return {"name": name, "state": "none", "words": f"{name}: in neither version."}
    if old is None or new is None:
        return {"name": name, "state": "only", "words": f"{name}: only in {new_label if old is None else old_label}."}
    a, b = code_lines(old), code_lines(new)
    if a == b:
        return {"name": name, "state": "same", "added": 0, "removed": 0, "words": f"{name}: the same code in both."}
    d = list(difflib.unified_diff(a, b, f"{name} ({old_label})", f"{name} ({new_label})", n=2, lineterm=""))
    added = sum(1 for ln in d if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in d if ln.startswith("-") and not ln.startswith("---"))
    out = {"name": name, "state": "changes", "added": added, "removed": removed, "diff": "\n".join(d[:MAX_DIFF_LINES]),
           "words": f"{name}: {added} line{'' if added == 1 else 's'} added, {removed} removed, from {old_label} to {new_label}."}
    if len(d) > MAX_DIFF_LINES:
        out["cut"] = f"the first {MAX_DIFF_LINES} of {len(d)} diff lines are shown"
    return out


def version_label(v: dict, approvals: dict) -> str:
    a = approvals.get(str(v.get("approval"))) or {}
    rules = ", ".join(a.get("rules") or []) or "the update"
    when = str(v.get("at") or "")[:16].replace("T", " ") + " UTC"
    return {"before": f"before the update for {rules} ({when})", "after": f"after the update for {rules} ({when})"}.get(
        str(v.get("kind")), f"{v.get('kind')} ({when})")


def versions_of(events: list[dict]) -> list[dict]:
    """The versions the record names, newest first: {id, kind, at, approval, notebooks, label}."""
    approvals = {e["id"]: e for e in events if e.get("kind") == "approve"}
    out = []
    for e in reversed(events):
        if e.get("kind") != "approve":
            continue
        for kind in ("after", "before"):
            vid = (e.get("versions") or {}).get(kind)
            if vid:
                v = {"id": vid, "kind": kind, "at": e.get("at"), "approval": e["id"], "notebooks": list(e.get("notebooks") or [])}
                v["label"] = version_label(v, approvals)
                out.append(v)
    return out


def sent_texts(outputs: list[dict], texts: dict | None) -> dict:
    """{notebook name: the code the update sends} for each output the dry run updates in place whose definition is a
    notebook (care_code.NOTEBOOK_OUTPUTS)."""
    from .care_code import NOTEBOOK_OUTPUTS
    out: dict = {}
    for x in outputs or []:
        if x.get("output") not in NOTEBOOK_OUTPUTS or (x.get("decision") or {}).get("action") != "update":
            continue
        a = x.get("answer") or {}
        nbs = a.get("notebooks") if x.get("output") == "pipeline" else [a.get("notebook")]
        for nb in nbs or []:
            if isinstance(nb, dict) and nb.get("name"):
                text = nb.get("content") if isinstance(nb.get("content"), str) else (texts or {}).get(str(nb["name"]))
                if isinstance(text, str):
                    out[str(nb["name"])] = text
    return out
