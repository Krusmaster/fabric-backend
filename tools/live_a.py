#!/usr/bin/env python3
"""Round LIVE-A (22 December 2026): one founder-run live test of the parts that are built but have never run against a
workspace: cost_sweep (R1 to R7), sweep_apply (a schedule off, its receipt, back on), the caretaker (/app's report),
the drift monitor (what it made and how its runs went) and product_life's retire (soft, and the soft delete of one item
Krusgraph built). docs/LIVE-TEST.md, section "LIVE-A", has the prerequisites, the commands and how to read the report.

It runs on the founder's own machine, with his own sign-in (the Azure CLI, MSAL, or tokens in the environment), against
ONE demo workspace he names on the command line. The engine's own functions do the work (sweep_readers.workspace_sweep,
sweep_apply.run, guided_care.report, product_life.status / retire / leftovers), so what is tested is the code the
product runs; this file only gives them the founder's tokens, keeps every request inside the named workspace, asks for
the typed confirmations and writes the receipts and the report.

    python3 tools/live_a.py --workspace "<demo workspace>"                       # read-only: every read step
    python3 tools/live_a.py --workspace "<demo workspace>" --steps token,sweep   # some of them
    python3 tools/live_a.py --workspace "<demo workspace>" --write apply --target <item id>/<schedule id>
    python3 tools/live_a.py --workspace "<demo workspace>" --write retire-soft --model <Krusgraph item>
    python3 tools/live_a.py --workspace "<demo workspace>" --write retire-delete --model <Krusgraph item> --item <id>

What it refuses, whatever the arguments say:
- any request to Fabric or Power BI about another workspace than the one named (the workspace list itself is read once,
  to find the named workspace by name), and any host other than Fabric, Power BI, OneLake and Microsoft's sign-in;
- any request that changes something, except the one request a confirmed write step announced (reads only otherwise:
  GET, and the POSTs that only read: getDefinition, executeQueries, queryactivityruns);
- deleting an item that is not in a Krusgraph item's outputs.json, is not a type Krusgraph makes, is where data lives
  (product_life.NEVER), or whose description in Fabric does not carry Krusgraph's plan marker (product_life's leftovers
  rule, workload_api.mark_of_description);
- a write step without --write naming it, and a write without the typed confirmation.

Each write has its undo, which the harness runs right after and checks by reading Fabric back:
  apply          switch_off -> receipt -> switch_on from the receipt (sweep_apply's own undo) -> read back
  retire-soft    the schedules read first -> retire soft (they are deleted) -> each created again from what was read
                 (Background Jobs - Schedule Execute) -> listed again
  retire-delete  retire delete (a soft delete, never hardDelete) -> Recoverable Items - Recover Item -> listed again

Output: report.md (paste it back), one JSON receipt per write, and calls.json (every request: method, address, status;
never a token or a body) in the --out folder. Nothing is sent anywhere else. No token is printed or written.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FABRIC = "https://api.fabric.microsoft.com"
POWERBI = "https://api.powerbi.com/v1.0/myorg"
RESOURCES = {"fabric": "https://api.fabric.microsoft.com", "powerbi": "https://analysis.windows.net/powerbi/api",
             "sql": "https://database.windows.net", "onelake": "https://storage.azure.com"}
GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
READ_STEPS = ("token", "sweep", "care", "monitor", "retire")
WRITE_STEPS = ("apply", "retire-soft", "retire-delete")
READ_POSTS = (re.compile(r"/getDefinition$"), re.compile(r"/executeQueries$"), re.compile(r"/queryactivityruns$"))
SIGN_IN_HOSTS = ("login.microsoftonline.com", "login.windows.net")
MONITOR_MARK = "Krusgraph drift monitor for "
VERSION = "live-a 1"

# ------------------------------------------------------------------ the audit, as data -----------------------------
# Every Fabric and Power BI REST call each part makes (the engine's code, read 22 December 2026 on origin/main add60b58),
# the Learn page it rests on and the delegated scopes it needs: every group must be met by one scope of it. `app` is the
# Entra app the part signs in through in the product: "hosted" (the MCP server and /app) or "fabric item" (the
# Krusgraph Model item in Fabric, the workload's own app). docs/LIVE-TEST.md, "LIVE-A", prints the same table.
CALLS = (
    # part, method, path, Learn page, scope groups, writes, app
    ("cost_sweep", "GET", "/v1/workspaces", "Workspaces - List Workspaces (Core)", (("Workspace.Read.All", "Workspace.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "GET", "/v1/workspaces/{ws}/items", "Items - List Items (Core)", (("Workspace.Read.All", "Workspace.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "GET", "/v1/workspaces/{ws}/items/{id}/jobs/{Pipeline|RunNotebook}/schedules", "Job Scheduler - List Item Schedules (Core)", (("Item.Read.All", "Item.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "GET", "/v1/workspaces/{ws}/items/{id}/jobs/instances", "Job Scheduler - List Item Job Instances (Core)", (("Item.Read.All", "Item.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "POST", "/v1/workspaces/{ws}/{notebooks|dataPipelines|semanticModels|reports|dataAgents|items}/{id}/getDefinition", "Items - Get Item Definition (Core), and the item type's own", (("Item.ReadWrite.All",),), False, "hosted"),
    ("cost_sweep", "GET", "/v1/operations/{op}, /v1/operations/{op}/result", "Long Running Operations - Get Operation State / Result (Core)", (), False, "hosted"),
    ("cost_sweep", "GET", "/v1/workspaces/{ws}/kqlDatabases", "Items - List KQL Databases (KQLDatabase)", (("Workspace.Read.All", "Workspace.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "GET", "Power BI /groups/{ws}/datasets/{id}/refreshSchedule", "Datasets - Get Refresh Schedule In Group (Power BI)", (("Dataset.Read.All", "Dataset.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "GET", "Power BI /groups/{ws}/datasets/{id}/refreshes?$top=100", "Datasets - Get Refresh History In Group (Power BI)", (("Dataset.Read.All", "Dataset.ReadWrite.All"),), False, "hosted"),
    ("cost_sweep", "SQL", "queryinsights.exec_requests_history (with source=, and R1/C1 in the workspace pass)", "Query insights in Fabric Data Warehousing", (("user_impersonation (Azure SQL Database)",),), False, "hosted"),
    ("cost_sweep", "GET", "OneLake DFS Files/krusgraph/unused/ (R2 class B)", "OneLake access with ADLS Gen2 APIs", (("user_impersonation (Azure Storage)",),), False, "hosted"),
    ("sweep_apply", "GET", "/v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid}", "Background Jobs - Get Execute Schedule (DataPipeline)", (("DataPipeline.Read.All", "DataPipeline.ReadWrite.All", "Item.Read.All", "Item.ReadWrite.All"),), False, "hosted"),
    ("sweep_apply", "PATCH", "/v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid}", "Background Jobs - Update Execute Schedule (DataPipeline)", (("DataPipeline.Execute.All", "Item.Execute.All"), ("DataPipeline.ReadWrite.All", "Item.ReadWrite.All")), True, "hosted"),
    ("sweep_apply", "GET", "/v1/workspaces/{ws}/items/{id}/jobs/RunNotebook/schedules/{sid}", "Job Scheduler - Get Item Schedule (Core)", (("Item.Read.All", "Item.ReadWrite.All"),), False, "hosted"),
    ("sweep_apply", "PATCH", "/v1/workspaces/{ws}/items/{id}/jobs/RunNotebook/schedules/{sid}", "Job Scheduler - Update Item Schedule (Core)", (("Item.Execute.All",), ("Item.ReadWrite.All",)), True, "hosted"),
    ("sweep_apply", "GET", "Power BI /groups/{ws}/datasets/{id}/refreshSchedule", "Datasets - Get Refresh Schedule In Group (Power BI)", (("Dataset.Read.All", "Dataset.ReadWrite.All"),), False, "hosted"),
    ("sweep_apply", "PATCH", "Power BI /groups/{ws}/datasets/{id}/refreshSchedule", "Datasets - Update Refresh Schedule In Group (Power BI); the model's owner", (("Dataset.ReadWrite.All",),), True, "hosted"),
    ("caretaker", "GET", "/v1/workspaces, /v1/workspaces/{ws}/items", "Workspaces - List Workspaces; Items - List Items (Core)", (("Workspace.Read.All", "Workspace.ReadWrite.All"),), False, "hosted"),
    ("caretaker", "POST", "/v1/workspaces/{ws}/items/{model}/getDefinition (outputs.json, source.json, review.json)", "Items - Get Item Definition (Core)", (("Item.ReadWrite.All",),), False, "hosted"),
    ("caretaker", "GET", "/v1/workspaces/{ws}/items/{id}/jobs/instances", "Job Scheduler - List Item Job Instances (Core)", (("Item.Read.All", "Item.ReadWrite.All"),), False, "hosted"),
    ("caretaker", "POST", "/v1/workspaces/{ws}/datapipelines/pipelineruns/{run}/queryactivityruns", "REST API capabilities for pipelines, Query activity runs (Data Factory)", (), False, "hosted"),
    ("caretaker", "SQL", "health table, INFORMATION_SCHEMA, the plan's counts (health, drift, re-check, verify)", "SQL analytics endpoint", (("user_impersonation (Azure SQL Database)",),), False, "hosted"),
    ("caretaker", "GET/POST", "Power BI /groups/{ws}/datasets/{id}/refreshes?$top=1, /executeQueries (verify)", "Datasets - Get Refresh History In Group; Execute Queries In Group (Power BI)", (("Dataset.Read.All", "Dataset.ReadWrite.All"),), False, "hosted"),
    ("caretaker", "POST", "/v1/workspaces/{ws}/items/{pipeline}/jobs/Pipeline/instances (Run the pipeline once)", "Job Scheduler - Run On Demand Item Job (Core)", (("DataPipeline.Execute.All", "Item.Execute.All"),), True, "hosted"),
    ("caretaker", "POST", "Power BI /groups/{ws}/datasets/{id}/refreshes (Refresh the model once)", "Datasets - Refresh Dataset In Group (Power BI)", (("Dataset.ReadWrite.All",),), True, "hosted"),
    ("drift_monitor", "POST", "/v1/workspaces/{ws}/notebooks, .../notebooks/{id}/updateDefinition", "Items - Create Notebook; Update Notebook Definition (Notebook)", (("Notebook.ReadWrite.All", "Item.ReadWrite.All"),), True, "hosted"),
    ("drift_monitor", "POST", "/v1/workspaces/{ws}/dataPipelines, .../dataPipelines/{id}/updateDefinition", "Items - Create Data Pipeline; Update Data Pipeline Definition (DataPipeline)", (("DataPipeline.ReadWrite.All", "Item.ReadWrite.All"),), True, "hosted"),
    ("drift_monitor", "GET", "/v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules (schedule=true)", "Background Jobs - List Execute Schedules (DataPipeline)", (("DataPipeline.Read.All", "DataPipeline.ReadWrite.All", "Item.Read.All", "Item.ReadWrite.All"),), False, "hosted"),
    ("drift_monitor", "POST", "/v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules (schedule=true)", "Background Jobs - Schedule Execute (DataPipeline)", (("DataPipeline.Execute.All", "Item.Execute.All"), ("DataPipeline.ReadWrite.All", "Item.ReadWrite.All")), True, "hosted"),
    ("drift_monitor", "GET", "in the notebook, each night: /v1/workspaces/{ws}/items, getDefinition of APIs for GraphQL", "Items - List Items; Get Item Definition (Core); notebookutils getToken('pbi')", (), False, "the identity that runs the notebook"),
    ("retire", "GET", "/v1/workspaces/{ws}/items", "Items - List Items (Core)", (("Workspace.Read.All", "Workspace.ReadWrite.All"),), False, "fabric item"),
    ("retire", "GET", "/v1/workspaces/{ws}/roleAssignments", "Workspaces - List Workspace Role Assignments (Core)", (("Workspace.Read.All", "Workspace.ReadWrite.All"),), False, "fabric item"),
    ("retire", "POST", "/v1/workspaces/{ws}/items/{model}/getDefinition (other Models, for leftovers)", "Items - Get Item Definition (Core)", (("Item.ReadWrite.All",),), False, "fabric item"),
    ("retire", "DELETE", "/v1/workspaces/{ws}/dataPipelines/{id}/jobs/execute/schedules/{sid} (soft)", "Background Jobs - Delete Execute Schedule (DataPipeline)", (("DataPipeline.ReadWrite.All", "Item.ReadWrite.All"),), True, "fabric item"),
    ("retire", "DELETE", "/v1/workspaces/{ws}/items/{id} (delete; never hardDelete)", "Items - Delete Item (Core); write permission on the item", (("Item.ReadWrite.All",),), True, "fabric item"),
    ("retire", "POST", "/v1/workspaces/{ws}/recoverableItems/{id}/recover (the undo; not sent by the product)", "Recoverable Items - Recover Item (Core); Admin, Member or Contributor", (("Item.ReadWrite.All",),), True, "fabric item"),
)


def app_scopes() -> dict[str, set[str]]:
    """What each Entra app has today, from the code that lists it (access.py and admin_steps.py; read, never changed)."""
    from fabric_backend import access, admin_steps
    hosted = {g.scope for g in access.table_grants() if g.resource in (access.FABRIC, access.POWERBI)}
    optional = {o.scope for o in access.OPT_IN}
    workload = {s for s, _res, why in admin_steps.workload_permissions() if not str(why).startswith("optional")}
    workload_opt = {s for s, _res, why in admin_steps.workload_permissions() if str(why).startswith("optional")}
    return {"hosted": hosted, "hosted_opt_in": optional, "fabric item": workload, "fabric item optional": workload_opt}


def has(groups, scopes: set[str] | None) -> bool | None:
    if not groups:
        return True
    if scopes is None:
        return None
    return all(any(s in scopes for s in g) for g in groups)


def needs_words(groups) -> str:
    return " and ".join("(" + " or ".join(g) + ")" if len(g) > 1 else g[0] for g in groups) or "none named"


def audit_rows(token_scopes: set[str] | None = None) -> list[dict]:
    apps = app_scopes()
    rows = []
    for part, method, path, learn, groups, writes, app in CALLS:
        sql_or_lake = any("(Azure" in s for g in groups for s in g)
        if sql_or_lake:                        # not a Fabric or Power BI scope: the SQL and Storage audiences
            sql = "SQL" in groups[0][0]
            word = "yes" if sql or app == "fabric item" else "no (only the Fabric item's app has Azure Storage)"
        elif app in ("hosted", "fabric item"):
            mine = apps[app]
            opt = apps["hosted_opt_in" if app == "hosted" else "fabric item optional"]
            word = "yes" if has(groups, mine) else ("optional, off unless consented" if has(groups, mine | opt) else "no")
        else:
            word = "n/a"
        rows.append({"part": part, "method": method, "path": path, "learn": learn, "needs": needs_words(groups),
                     "writes": writes, "app": app, "app_has": word,
                     "token_has": ("n/a" if sql_or_lake or not groups else
                                   {True: "yes", False: "no", None: "unknown"}[has(groups, token_scopes)])})
    return rows


# ------------------------------------------------------------------ the guard --------------------------------------

class Refused(Exception):
    """A request the harness does not send: the message says why."""


class Guard:
    """Every request of this run goes through check(): only the named workspace, only reads unless a confirmed write
    step allowed one exact request. Each request is recorded (method, address, status), never its token or body."""

    def __init__(self, workspace_id: str, send=None):
        self.ws = str(workspace_id).lower()
        self.allowed: set[tuple[str, str]] = set()
        self.calls: list[dict] = []
        self._send = send
        self.listing_ok = True                    # GET /v1/workspaces, to find the workspace by name

    def allow(self, method: str, url: str) -> None:
        self.allowed.add((method.upper(), url))

    def disallow(self) -> None:
        self.allowed.clear()

    def check(self, method: str, url: str) -> None:
        method = method.upper()
        u = urlsplit(url)
        host, path = (u.hostname or "").lower(), u.path
        if host in SIGN_IN_HOSTS:
            return
        if host == "api.fabric.microsoft.com":
            ids = re.findall(rf"/workspaces/({GUID})", path)
            if not ids:
                if path.rstrip("/") == "/v1/workspaces" and method == "GET" and self.listing_ok:
                    return
                if re.match(rf"^/v1/operations/{GUID}(/result)?$", path) and method == "GET":
                    return
                raise Refused(f"{method} {path}: not about the named workspace")
        elif host == "api.powerbi.com":
            ids = re.findall(rf"/groups/({GUID})", path)
            if not ids:
                if path.rstrip("/") == "/v1.0/myorg/groups" and method == "GET" and self.listing_ok:
                    return
                raise Refused(f"{method} {path}: not about the named workspace")
        elif host == "onelake.dfs.fabric.microsoft.com":
            ids = [p for p in path.split("/")[1:2] if p]
            if method not in ("GET", "HEAD"):
                raise Refused(f"{method} {path}: OneLake is only read")
        else:
            raise Refused(f"{method} {host}: not a host this harness talks to")
        if any(i.lower() != self.ws for i in ids):
            raise Refused(f"{method} {path}: another workspace than the one named on the command line")
        if method in ("GET", "HEAD"):
            return
        if method == "POST" and any(p.search(path) for p in READ_POSTS):
            return
        if (method, url) in self.allowed:
            return
        raise Refused(f"{method} {path}: a change no confirmed write step announced")

    def request(self, method: str, url: str, **kw):
        try:
            self.check(method, url)
        except Refused as e:
            self.calls.append({"method": method.upper(), "url": _shown(url), "status": "refused", "why": str(e)})
            raise
        if self._send is not None:
            r = self._send(method.lower(), url, json=kw.get("json"))
        else:
            import requests
            sess = kw.pop("_session", None) or requests.Session()
            r = _ORIGINAL(sess, method, url, **{k: v for k, v in kw.items() if k != "_session"})
        self.calls.append({"method": method.upper(), "url": _shown(url), "status": getattr(r, "status_code", 0)})
        return r


def _shown(url: str) -> str:
    u = urlsplit(url)
    return f"{u.hostname}{u.path}" + (f"?{u.query}" if u.query else "")


_ORIGINAL = None


class installed:
    """Routes every `requests` call of this process through the guard (the engine's own calls included), for the run."""

    def __init__(self, guard: Guard):
        self.guard = guard

    def __enter__(self):
        global _ORIGINAL
        import requests.sessions as rs
        if _ORIGINAL is None:
            _ORIGINAL = rs.Session.request
        guard = self.guard

        def request(sess, method, url, *args, **kw):
            if args:
                raise Refused("positional arguments to requests are not used by the engine")
            return guard.request(method, url, _session=sess, **kw)
        self._saved = rs.Session.request
        rs.Session.request = request
        return guard

    def __exit__(self, *exc):
        import requests.sessions as rs
        rs.Session.request = self._saved
        return False


# ------------------------------------------------------------------ tokens -----------------------------------------

def token_scopes(token: str | None) -> set[str] | None:
    from fabric_backend.pipeline_jobs import token_scopes as _scp
    return _scp(token)


def token_claim(token: str | None, claim: str):
    try:
        part = str(token or "").split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get(claim)
    except Exception:  # noqa: BLE001 - an opaque token: no claim
        return None


class Tokens:
    """The founder's own tokens, per audience, fetched once each; the same shape as guided_app.SessionTokens, so the
    caretaker's code (server.workload_tokens) takes them as they are."""

    def __init__(self, get, tenant: str = ""):
        self._get, self._cache = get, {}
        self.tenant, self.who, self.app_id = tenant, "live-a", None

    def token(self, kind: str) -> str:
        if kind not in self._cache:
            self._cache[kind] = self._get(kind)
        return self._cache[kind]

    def fabric(self) -> str:
        return self.token("fabric")

    def powerbi(self) -> str:
        return self.token("powerbi")

    def sql(self) -> str:
        return self.token("sql")

    def onelake(self) -> str:
        return self.token("onelake")

    def for_url(self, url: str) -> str:
        host = (urlsplit(url).hostname or "").lower()
        return self.powerbi() if host == "api.powerbi.com" else self.onelake() if host.startswith("onelake") else self.fabric()


def az_getter(tenant: str = ""):
    def get(kind: str) -> str:
        cmd = ["az", "account", "get-access-token", "--resource", RESOURCES[kind], "--query", "accessToken", "-o", "tsv"]
        if tenant:
            cmd += ["--tenant", tenant]
        try:
            return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
        except FileNotFoundError:
            raise SystemExit("The Azure CLI (az) is not on this machine: install it and run `az login`, or use "
                             "--token-source env.") from None
        except subprocess.CalledProcessError as e:
            raise SystemExit(f"az gave no {kind} token: {' '.join((e.stderr or '').split())[:200]} Run `az login`.") from None
    return get


ENV_TOKENS = {"fabric": "KRUSGRAPH_LIVE_TOKEN_FABRIC", "powerbi": "KRUSGRAPH_LIVE_TOKEN_POWERBI",
              "sql": "KRUSGRAPH_LIVE_TOKEN_SQL", "onelake": "KRUSGRAPH_LIVE_TOKEN_ONELAKE"}


def env_getter(environ=None):
    environ = os.environ if environ is None else environ

    def get(kind: str) -> str:
        v = environ.get(ENV_TOKENS[kind], "").strip()
        if not v:
            raise SystemExit(f"Set {ENV_TOKENS[kind]} to a {kind} access token, or use --token-source az.")
        return v
    return get


def msal_getter(client_id: str, tenant: str):
    """An interactive sign-in with a public client (an app registration of your own that allows it); untested here."""
    def get(kind: str) -> str:
        import msal  # noqa: PLC0415 - only when asked for
        app = msal.PublicClientApplication(client_id, authority=f"https://login.microsoftonline.com/{tenant or 'organizations'}")
        got = app.acquire_token_interactive(scopes=[RESOURCES[kind] + "/.default"])
        if "access_token" not in got:
            raise SystemExit(f"MSAL gave no {kind} token: {got.get('error_description', got.get('error'))}")
        return got["access_token"]
    return get


class Http:
    """(method, url, json=None) -> response, with the founder's token for the audience, through the guard."""

    def __init__(self, guard: Guard, tokens: Tokens):
        self.guard, self.tokens = guard, tokens

    def headers(self, url: str) -> dict:
        return {"Authorization": f"Bearer {self.tokens.for_url(url)}", "Content-Type": "application/json"}

    def __call__(self, method: str, url: str, json=None, **_):
        kw = {"headers": self.headers(url), "timeout": 60}
        if json is not None:
            kw["json"] = json
        return self.guard.request(method, url, **kw)

    def get_json(self, url: str) -> dict:
        r = self("get", url)
        if getattr(r, "status_code", 0) >= 400:
            raise RuntimeError(f"GET {_shown(url)} answered HTTP {r.status_code}")
        return r.json() or {}

    def pages(self, url: str, limit: int = 20) -> list[dict]:
        out, pages = [], 0
        while url and pages < limit:
            body = self.get_json(url)
            out += list(body.get("value") or [])
            url, pages = body.get("continuationUri"), pages + 1
        return out


def wait_operation(http: Http, r, sleep=time.sleep, polls: int = 30) -> dict:
    """A long-running operation to its end (Long Running Operations - Get Operation State)."""
    code = getattr(r, "status_code", 0)
    if code != 202:
        return {"status": "Succeeded" if code < 400 else "Failed", "http": code}
    headers = getattr(r, "headers", {}) or {}
    op = headers.get("x-ms-operation-id") or str(headers.get("Location", "")).rstrip("/").split("/")[-1]
    for _ in range(polls):
        sleep(float(headers.get("Retry-After") or 2))
        state = http.get_json(f"{FABRIC}/v1/operations/{op}")
        if state.get("status") in ("Succeeded", "Failed", "Undefined"):
            return {"status": state["status"], "operation": op, "error": state.get("error")}
    return {"status": "timeout", "operation": op}


# ------------------------------------------------------------------ the run ----------------------------------------

def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Run:
    def __init__(self, http: Http, ws: dict, out: Path, ask=input, sleep=time.sleep, pause: bool = False):
        self.http, self.ws, self.out, self.ask, self.sleep, self.pause = http, ws, out, ask, sleep, pause
        self.sections: list[dict] = []
        self.receipts: list[str] = []
        self._items: list[dict] | None = None

    @property
    def wsid(self) -> str:
        return self.ws["id"]

    def items(self, fresh: bool = False) -> list[dict]:
        if self._items is None or fresh:
            self._items = self.http.pages(f"{FABRIC}/v1/workspaces/{self.wsid}/items")
        return self._items

    def section(self, title: str, status: str, lines: list[str], table: str = "") -> dict:
        s = {"title": title, "status": status, "lines": lines, "table": table}
        self.sections.append(s)
        return s

    def confirm(self, phrase: str, what: str) -> bool:
        said = self.ask(f"\n{what}\nType exactly  {phrase}  to go ahead (anything else stops this step): ")
        return str(said or "").strip() == phrase

    def receipt(self, name: str, body: dict) -> str:
        self.out.mkdir(parents=True, exist_ok=True)
        path = self.out / f"receipt-{len(self.receipts) + 1:02d}-{name}.json"
        path.write_text(json.dumps(body, indent=2, default=str), encoding="utf-8")
        self.receipts.append(path.name)
        return path.name


def resolve_workspace(http: Http, named: str) -> dict:
    """The named workspace: by id (Get Workspace) or by its exact name (List Workspaces); refused when not one."""
    named = (named or "").strip()
    if not named:
        raise Refused("Name the demo workspace with --workspace.")
    if re.fullmatch(GUID, named):
        http.guard.ws, http.guard.listing_ok = named.lower(), False
        body = http.get_json(f"{FABRIC}/v1/workspaces/{named}")
        return {"id": named.lower(), "name": body.get("displayName") or named}
    found = [w for w in http.pages(f"{FABRIC}/v1/workspaces") if w.get("displayName") == named]
    if len(found) != 1:
        raise Refused(f"{len(found)} workspaces are named exactly {named!r}; name one by its id instead.")
    http.guard.listing_ok = False                    # from here on, only the named workspace
    http.guard.ws = str(found[0]["id"]).lower()
    return {"id": http.guard.ws, "name": named}


# --- token ---------------------------------------------------------------------------------------------------------

def step_token(run: Run) -> None:
    tok = run.http.tokens
    scp_f, scp_p = token_scopes(tok.fabric()), token_scopes(tok.powerbi())
    mine = None if scp_f is None and scp_p is None else (scp_f or set()) | (scp_p or set())
    rows = audit_rows(mine)
    head = "| Part | Call | Learn page | Needs | Writes | App | App has | Your token has |\n|---|---|---|---|---|---|---|---|"
    table = head + "\n" + "\n".join(
        f"| {r['part']} | `{r['method']} {r['path']}` | {r['learn']} | {r['needs']} | {'yes' if r['writes'] else 'no'} | "
        f"{r['app']} | {r['app_has']} | {r['token_has']} |" for r in rows)
    lacking = sorted({r["needs"] for r in rows if r["token_has"] == "no"})
    lines = [f"Fabric token: {'scopes not readable' if scp_f is None else f'{len(scp_f)} scopes'}; Power BI token: "
             f"{'scopes not readable' if scp_p is None else f'{len(scp_p)} scopes'}. Tenant {token_claim(tok.fabric(), 'tid') or 'unknown'}.",
             "The harness runs with YOUR token, not the product's Entra app: a call that works here can still be refused "
             "for the product where the column 'App has' says no or optional."]
    lines += [f"Your token lacks: {x}" for x in lacking] or ["Your token carries every scope these parts name."]
    run.section("Token and scopes", "info" if not lacking else "warn", lines, table)


# --- cost_sweep ----------------------------------------------------------------------------------------------------

class SweepReader:
    """sweep_readers.workspace_sweep's reads, as server._SweepReader makes them, with the founder's token: REST only
    (no SQL endpoint, so R1, C1 and R4 are said as not checked; no OneLake, so R2's class B lists are not read)."""

    def __init__(self, run: Run):
        self.run, self.http = run, run.http

    def items(self):
        return self.run.items()

    def schedules(self, item):
        from fabric_backend import sweep_readers as sw
        return self.http.pages(f"{FABRIC}/v1/workspaces/{self.run.wsid}/items/{item['id']}/jobs/{sw.RUNNABLE[item['type']]}/schedules", 3)

    def runs(self, item):
        return self.http.pages(f"{FABRIC}/v1/workspaces/{self.run.wsid}/items/{item['id']}/jobs/instances", 3)

    def refresh_schedule(self, model):
        return self.http.get_json(f"{POWERBI}/groups/{self.run.wsid}/datasets/{model['id']}/refreshSchedule")

    def refreshes(self, model):
        from fabric_backend import sweep_readers as sw
        return list(self.http.get_json(f"{POWERBI}/groups/{self.run.wsid}/datasets/{model['id']}/refreshes?$top={sw.REFRESH_TOP}").get("value") or [])

    def definition(self, item):
        from fabric_backend import lineage, sweep_readers as sw
        return lineage.rest_definition_parts(self.run.wsid, sw.ROUTES[item["type"]], item["id"], self.http.headers(FABRIC),
                                             "TMDL" if item["type"] == "SemanticModel" else None)

    def unused(self, lakehouse):
        return None

    def kql_databases(self):
        return self.http.pages(f"{FABRIC}/v1/workspaces/{self.run.wsid}/kqlDatabases", 3)


def same_schedule_ids(run: Run) -> list[str]:
    """cost_sweep lists a pipeline's schedules on the generic route (job type Pipeline); sweep_apply and retire change
    them on the pipeline's own route (jobs/execute). Both must name the same schedules: read both and compare."""
    out = []
    for it in [i for i in run.items() if i.get("type") == "DataPipeline"][:10]:
        base = f"{FABRIC}/v1/workspaces/{run.wsid}"
        try:
            a = {s.get("id") for s in run.http.pages(f"{base}/items/{it['id']}/jobs/Pipeline/schedules", 3)}
            b = {s.get("id") for s in run.http.pages(f"{base}/dataPipelines/{it['id']}/jobs/execute/schedules", 3)}
        except Exception as e:  # noqa: BLE001 - said, not fatal
            out.append(f"{it.get('displayName')}: not read ({e})")
            continue
        out.append(f"{it.get('displayName')}: {len(a)} schedule(s) on the generic route, {len(b)} on the pipeline's route, "
                   + ("the same ids" if a == b else "DIFFERENT ids: sweep_apply would not find what cost_sweep names"))
    return out


def step_sweep(run: Run) -> list[dict]:
    from fabric_backend import sweep_readers as sw
    got = sw.workspace_sweep(SweepReader(run), run.ws["name"], 30)
    findings = got.get("findings") or []
    head = "| Rank | Rule | Item | Says | switch_off |\n|---|---|---|---|---|"

    def names(f: dict) -> str:
        if f.get("item"):
            return f"{f['item'].get('name')} ({f['item'].get('type')})"
        many = list(f.get("items") or []) + [{**x, "type": g.get("type")} for g in f.get("same_definition") or []
                                             for x in g.get("items") or []]
        return ", ".join(f"{x.get('name') or x.get('displayName')} ({x.get('type')})" for x in many[:8])
    table = head + "\n" + "\n".join(
        f"| {n} | {f.get('rule')} | {names(f)} | {str(f.get('says') or f.get('title') or '')[:160]} | "
        f"{' '.join('`' + s + '`' for s in f.get('switch_off') or [])} |" for n, f in enumerate(findings, 1))
    not_read = got.get("not_read") or []
    lines = [f"{len(findings)} finding(s); reads: " + ", ".join(f"{k} {v}" for k, v in sorted((got.get("read") or {}).items())
                                                                if isinstance(v, int))]
    lines += [f"Not read: {x.get('item')} ({x.get('type')}), {x.get('read')}: {x.get('reason')} {x.get('error', '')}".strip()
              for x in not_read]
    lines += ["Schedule ids, both routes: " + x for x in same_schedule_ids(run)]
    lines.append("Expected on the demo workspace: the planted findings (a schedule nothing reads, a refreshed model with no "
                 "report, an item named like a copy) and no 'Not read' line.")
    differ = any("DIFFERENT" in x for x in lines)
    run.section("cost_sweep (read-only)", "fail" if differ else ("warn" if not_read else "pass"), lines, table if findings else "")
    return findings


# --- sweep_apply ---------------------------------------------------------------------------------------------------

def step_apply(run: Run, targets: list[str]) -> None:
    from fabric_backend import sweep_apply as sa
    if not targets:
        run.section("sweep_apply", "skipped", ["Give --target <item id>/<schedule id> (or <model id>/refresh), from the "
                                               "cost_sweep table's switch_off column."])
        return
    tok = run.http.tokens
    scopes = {"Fabric": token_scopes(tok.fabric()), "Power BI": token_scopes(tok.powerbi())}
    by = str(token_claim(tok.fabric(), "name") or "the founder")
    lines, status = [], "pass"
    for target in targets:
        items = run.items(fresh=True)
        dry = sa.run(run.http, run.http, run.wsid, items, switch_off=[target], dry_run=True, by=by, scopes=scopes)
        row = dry["items"][0]
        if row["status"] != "ready":
            lines.append(f"{target}: not switched ({row['status']}, {row.get('kind', '')}: {row.get('why') or row.get('says')}).")
            status = "fail" if row["status"] == "refused" else status
            continue
        name = row["item"]["name"]
        if not run.confirm(f"switch off {name}", f"{row['would']}\nRequest: {row['request']['method']} {row['request']['url']}\n"
                                                  f"Body: {json.dumps(row['request']['body'])}\nThen the harness switches it "
                                                  "back on from the receipt and reads it back."):
            lines.append(f"{name}: not confirmed; nothing sent.")
            status = "skipped" if status == "pass" else status
            continue
        run.http.guard.allow("PATCH", row["request"]["url"])
        try:
            off = sa.run(run.http, run.http, run.wsid, items, switch_off=[target], dry_run=False, confirmed=[row["confirm"]],
                         by=by, scopes=scopes)
            done = off["items"][0]
            rec = done.get("receipt")
            if not rec:
                lines.append(f"{name}: the switch-off was not done ({done['status']}: {done.get('why') or done.get('hint')}).")
                status = "fail"
                continue
            run.receipt(f"apply-off-{target.replace('/', '_')}", {"answer": off})
            lines.append(f"{name}: switched off; read back {'as expected' if rec['verified'] else 'NOT as expected'}; receipt {rec['receipt']}.")
            if run.pause:
                run.ask("Look at it in Fabric now if you like; press Enter to switch it back on. ")
            back_dry = sa.run(run.http, run.http, run.wsid, items, switch_on=[rec], dry_run=True, by=by, scopes=scopes)
            brow = back_dry["items"][0]
            if brow["status"] != "ready":
                lines.append(f"{name}: UNDO NOT READY ({brow['status']}: {brow.get('why') or brow.get('says')}). Switch it on in "
                             f"Fabric from the receipt.")
                status = "fail"
                continue
            on = sa.run(run.http, run.http, run.wsid, items, switch_on=[rec], dry_run=False, confirmed=[brow["confirm"]],
                        by=by, scopes=scopes)
            orow = on["items"][0]
            run.receipt(f"apply-on-{target.replace('/', '_')}", {"answer": on})
            ok = orow.get("status") == "switched_on" and (orow.get("receipt") or {}).get("verified")
            lines.append(f"{name}: switched back on; read back {'equal to the receipt' if ok else 'NOT equal to the receipt'}."
                         + (" " + sa.PAST_START if ok else ""))
            status = status if ok and rec["verified"] else "fail"
        finally:
            run.http.guard.disallow()
    run.section("sweep_apply: off, receipt, back on", status, lines)


# --- caretaker -----------------------------------------------------------------------------------------------------

def step_care(run: Run) -> None:
    from fabric_backend import guided_care, server
    tokens = run.http.tokens
    sid = "live-a-" + now_utc()
    real = server._workspaces

    def only_named(headers):                        # the caretaker looks only in the named workspace
        return [{"id": run.wsid, "name": run.ws["name"], "displayName": run.ws["name"]}]
    server._workspaces = only_named
    try:
        products = guided_care.find_products(tokens, sid)
        lines, status = [f"{len(products)} data product(s) found in {run.ws['name']}."], "pass" if products else "warn"
        for p in products:
            rep = guided_care.report(tokens, sid, p["id"])
            if rep.get("error"):
                lines.append(f"{p.get('name')}: {rep['error']}")
                status = "fail"
                continue
            lines.append(f"**{p.get('name')}**: {rep.get('say')}")
            for s in rep.get("sections") or []:
                lines.append(f"- {s.get('title')}: {s.get('state')}; " + " / ".join(str(x) for x in (s.get("lines") or [])[:4]))
                if s.get("state") in ("not_read", "late"):
                    status = "warn" if status == "pass" else status
            acts = [a.get("label") or a.get("act") for a in rep.get("actions") or []]
            lines.append("- Proposed: " + (", ".join(acts) if acts else "nothing"))
            if rep.get("code"):
                lines.append(f"- Pipeline code card: {len((rep['code'] or {}).get('issues') or [])} issue(s)")
        lines.append("Expected after the deliberately broken run: Pipeline runs says failed with Fabric's message, and "
                     "'Update the build in place' is proposed first. Nothing is written by the report.")
    finally:
        server._workspaces = real
    run.section("Caretaker report (read-only)", status, lines)


# --- drift monitor -------------------------------------------------------------------------------------------------

def step_monitor(run: Run, name: str = "") -> None:
    items = run.items()
    if name:
        nbs = [i for i in items if i.get("type") == "Notebook" and i.get("displayName") == name]
        pls = [i for i in items if i.get("type") == "DataPipeline" and i.get("displayName") == f"{name}_nightly"]
    else:
        nbs = [i for i in items if i.get("type") == "Notebook" and str(i.get("description") or "").startswith(MONITOR_MARK)]
        pls = [i for i in items if i.get("type") == "DataPipeline" and str(i.get("description") or "").startswith(MONITOR_MARK)]
    lines, status = [f"{len(nbs)} monitor notebook(s), {len(pls)} monitor pipeline(s)."], "pass"
    if not pls:
        run.section("Drift monitor (read-only)", "warn", lines + ["No drift monitor here yet: create it with "
                                                                 "create_drift_monitor (dry_run=false) first."])
        return
    for pl in pls:
        base = f"{FABRIC}/v1/workspaces/{run.wsid}"
        sch = run.http.pages(f"{base}/dataPipelines/{pl['id']}/jobs/execute/schedules", 3)
        runs = sorted(run.http.pages(f"{base}/items/{pl['id']}/jobs/instances", 3),
                      key=lambda x: str(x.get("startTimeUtc") or ""), reverse=True)[:5]
        lines.append(f"**{pl.get('displayName')}**: {len(sch)} schedule(s): " + "; ".join(
            f"{'on' if s.get('enabled') else 'off'} {(s.get('configuration') or {}).get('type')} "
            f"{(s.get('configuration') or {}).get('times') or (s.get('configuration') or {}).get('interval')}" for s in sch))
        for j in runs:
            why = ((j.get("failureReason") or {}).get("message") or "")[:200]
            lines.append(f"- run {j.get('startTimeUtc')} ({j.get('invokeType')}): {j.get('status')}" + (f": {why}" if why else ""))
        if not runs:
            lines.append("- no run yet: run the pipeline once by hand (the first run saves the baseline), then let the "
                         "schedule run it one night.")
            status = "warn"
        elif runs[0].get("status") != "Completed":
            status = "fail"
    lines.append("Expected: the first manual run Completed ('first run'), and the next night's Scheduled run Completed.")
    run.section("Drift monitor (read-only)", status, lines)


# --- retire --------------------------------------------------------------------------------------------------------

def models(run: Run) -> list[dict]:
    from fabric_backend import product_life as life
    return [i for i in run.items() if life.MODEL_TYPES.match(str(i.get("type") or ""))]


def read_parts(run: Run, item_id: str) -> list[dict]:
    from fabric_backend.lineage import _definition_response
    r = _definition_response(f"{FABRIC}/v1/workspaces/{run.wsid}/items/{item_id}/getDefinition", run.http.headers(FABRIC))
    return (r.json().get("definition") or {}).get("parts", [])


def product_of(run: Run, model: str) -> tuple[dict, dict]:
    """(the Krusgraph item, its outputs.json), by the item's name or id."""
    from fabric_backend import product_life as life
    ms = [m for m in models(run) if model in (m.get("displayName"), str(m.get("id")).lower(), str(m.get("id")))]
    if len(ms) != 1:
        raise Refused(f"{len(ms)} Krusgraph items match {model!r} in {run.ws['name']}; name one with --model.")
    outputs = life.outputs_of_definition(read_parts(run, ms[0]["id"]))
    if not outputs:
        raise Refused(f"{ms[0].get('displayName')} has no outputs.json: it has built nothing.")
    return ms[0], outputs


def marked(listed: dict | None) -> bool:
    from fabric_backend.workload_api import mark_of_description
    return bool(listed and mark_of_description(listed.get("description")))


def step_retire(run: Run, model: str = "") -> None:
    from fabric_backend import product_life as life
    ms = models(run)
    if not ms:
        run.section("Retire (read-only)", "warn", ["No Krusgraph item in this workspace: build a test data product first."])
        return
    chosen = [m for m in ms if not model or model in (m.get("displayName"), str(m.get("id")).lower(), str(m.get("id")))]
    lines, status = [], "pass"
    for m in chosen:
        outputs = life.outputs_of_definition(read_parts(run, m["id"]))
        if not outputs:
            lines.append(f"{m.get('displayName')}: no outputs.json (nothing built).")
            continue
        product = m.get("displayName")
        listed = {i["id"]: i for i in run.items()}
        listings = {run.wsid: listed}
        rows = life.status(outputs, listings)
        lines.append(f"**{product}**: " + ", ".join(f"{s} {sum(1 for r in rows if r['state'] == s)}" for s in life.STATES
                                                   if any(r["state"] == s for r in rows)))
        base = {"outputs": outputs, "product": product, "workspace": run.wsid, "dry_run": True}
        soft = life.retire(run.http, {**base, "scope": "soft"}, listings)
        dele = life.retire(run.http, {**base, "scope": "delete"}, listings)
        lines.append(f"- soft, dry run: {soft['words']}")
        lines.append(f"- delete, dry run: {dele['words']}")
        for x in dele.get("items") or []:
            lines.append(f"  - {x['type']} {x['name']} `{x['id']}`: Krusgraph marker in Fabric "
                         f"{'yes' if marked(listed.get(x['id'])) else 'NO: the harness will not delete it'}")
        for x in dele.get("refused") or []:
            lines.append(f"  - refused: {x.get('name') or x.get('id')}: {x['why']}")
        plan_id = next((c["plan"].get("plan_id") for c in life.active(outputs) if isinstance(c.get("plan"), dict)), None)
        lefts = life.leftovers(run.http, run.wsid, outputs, m["id"], plan_id, lambda w, i: read_parts(run, i))
        lines.append(f"- leftovers: {len(lefts['leftovers'])}" + (f"; Models not read: {', '.join(lefts['unread_models'])}"
                                                                  if lefts["unread_models"] else ""))
        people = life.people(run.http, run.wsid)
        lines.append(f"- people with a role in the workspace: {'not read' if people is None else len(people)}")
        if people is None:
            status = "warn"
    run.section("Retire (read-only: status, dry runs, leftovers)", status, lines)


def step_retire_soft(run: Run, model: str) -> None:
    from fabric_backend import product_life as life
    m, outputs = product_of(run, model)
    product = m.get("displayName")
    listings = {run.wsid: {i["id"]: i for i in run.items(fresh=True)}}
    req = {"outputs": outputs, "product": product, "workspace": run.wsid, "scope": "soft", "dry_run": True}
    dry = life.retire(run.http, req, listings)
    steps = [s for s in dry["steps"] if s["action"] == "remove_schedule"]
    if not steps:
        run.section("Retire soft: schedules off, then back", "skipped", [dry["words"]])
        return
    before = []
    for s in steps:                                 # the address product_life sends, so the guard allows exactly it
        url = f"{FABRIC}/v1/workspaces/{s['workspace']}/dataPipelines/{s['id']}/jobs/execute/schedules/{s['schedule_id']}"
        r = run.http("get", url)
        before.append({**s, "url": url, "http": r.status_code, "schedule": r.json() if r.status_code < 400 else None})
    gone = [b for b in before if b["schedule"] is None]
    words = "\n".join(f"- {b['words']} ({'read' if b['schedule'] else 'NOT in Fabric, HTTP %d' % b['http']})" for b in before)
    if not run.confirm(f"remove schedules of {product}", f"{dry['words']}\n{words}\nThen the harness creates each schedule "
                                                         "again from what it read and lists them."):
        run.section("Retire soft: schedules off, then back", "skipped", ["Not confirmed; nothing sent."])
        return
    for b in before:
        run.http.guard.allow("DELETE", b["url"])
    try:
        done = life.retire(run.http, {**req, "dry_run": False, "confirm": dry["confirm"]}, listings)
    finally:
        run.http.guard.disallow()
    run.receipt("retire-soft", {"before": before, "answer": done, "at": now_utc()})
    lines, status = [done["words"]], "pass"
    for b in before:
        if not b["schedule"]:
            continue
        create = f"{FABRIC}/v1/workspaces/{b['workspace']}/dataPipelines/{b['id']}/jobs/execute/schedules"
        body = {"enabled": bool(b["schedule"].get("enabled")), "configuration": b["schedule"].get("configuration")}
        run.http.guard.allow("POST", create)
        try:
            r = run.http("post", create, json=body)
        finally:
            run.http.guard.disallow()
        now = run.http.pages(create, 3)
        back = [x for x in now if x.get("configuration") == body["configuration"] and bool(x.get("enabled")) == body["enabled"]]
        run.receipt("retire-soft-undo", {"request": {"method": "POST", "url": create, "body": body}, "http": r.status_code,
                                         "answer": r.json() if r.status_code < 400 else None, "listed_after": now})
        lines.append(f"{b['name']}: schedule {b['schedule_id']} removed; created again: HTTP {r.status_code}, "
                     + (f"listed with the same configuration (new id {back[0].get('id')})" if back else "NOT listed again"))
        status = status if back else "fail"
    if gone:
        lines.append(f"{len(gone)} recorded schedule(s) were not in Fabric before the step.")
    lines.append("The new schedule has a new id; the Krusgraph item's outputs.json still names the old one (see the report's "
                 "decisions).")
    run.section("Retire soft: schedules off, then back", status, lines)


def step_retire_delete(run: Run, model: str, item_id: str) -> None:
    from fabric_backend import product_life as life
    item_id = str(item_id or "").lower()
    if not re.fullmatch(GUID, item_id):
        raise Refused("retire-delete takes one item id with --item.")
    m, outputs = product_of(run, model)
    product = m.get("displayName")
    listed = {i["id"]: i for i in run.items(fresh=True)}
    it = listed.get(item_id)
    if not it:
        raise Refused(f"{item_id} is not in {run.ws['name']}.")
    if it.get("type") in life.NEVER or it.get("type") not in life.DELETABLE:
        raise Refused(f"{it.get('displayName')} is a {it.get('type')}: Krusgraph never deletes one.")
    if not marked(it):
        raise Refused(f"{it.get('displayName')}'s description in Fabric carries no Krusgraph plan marker: the harness deletes "
                      "only what carries it.")
    listings = {run.wsid: listed}
    req = {"outputs": outputs, "product": product, "workspace": run.wsid, "scope": "delete", "items": [item_id], "dry_run": True}
    dry = life.retire(run.http, req, listings)
    if not dry.get("items"):
        raise Refused("; ".join(f"{x.get('name') or x.get('id')}: {x['why']}" for x in dry.get("refused") or []) or dry["words"])
    if not run.confirm(f"delete {it.get('displayName')}", f"{dry['words']}\nA soft delete (never hardDelete); the harness "
                                                          "then recovers it (Recoverable Items - Recover Item) and lists it."):
        run.section("Retire delete: one item, then recovered", "skipped", ["Not confirmed; nothing sent."])
        return
    typed = run.ask(f"product_life's own rule: type the data product's name, {product}: ")
    url = f"{FABRIC}/v1/workspaces/{dry['items'][0]['workspace']}/items/{item_id}"     # as product_life sends it
    run.http.guard.allow("DELETE", url)
    try:
        done = life.retire(run.http, {**req, "dry_run": False, "confirm": dry["confirm"], "typed_name": str(typed or "").strip()},
                           listings)
    except life.Refused as e:
        run.section("Retire delete: one item, then recovered", "skipped", [f"Refused by product_life: {e}"])
        return
    finally:
        run.http.guard.disallow()
    run.receipt("retire-delete", {"item": it, "answer": done, "at": now_utc()})
    res = done["results"][0]
    lines = [f"{it.get('displayName')}: {res['result']} (HTTP {res.get('http')})."]
    still = item_id in {i["id"] for i in run.items(fresh=True)}
    lines.append("Listed after the delete: " + ("YES (not deleted?)" if still else "no, as expected"))
    if res["result"] != "deleted":
        run.section("Retire delete: one item, then recovered", "fail", lines)
        return
    if run.pause:
        run.ask("Look at the workspace now if you like; press Enter to recover the item. ")
    undo = res.get("undo") or life.recover_call(run.wsid, item_id)
    run.http.guard.allow("POST", undo["url"])
    try:
        r = run.http("post", undo["url"])
        op = wait_operation(run.http, r, run.sleep)
    finally:
        run.http.guard.disallow()
    back = run.items(fresh=True)
    again = [i for i in back if i["id"] == item_id]
    run.receipt("retire-delete-undo", {"request": undo, "http": r.status_code, "operation": op, "listed_again": bool(again)})
    lines.append(f"Recover: HTTP {r.status_code}, {op.get('status')}; listed again with the same id: {'yes' if again else 'NO'}"
                 + ("" if again else ". Recover it in the Fabric portal (the workspace's recycle bin) and say so."))
    run.section("Retire delete: one item, then recovered", "pass" if again and not still else "fail", lines)


# ------------------------------------------------------------------ the report -------------------------------------

MARK = {"pass": "PASS", "fail": "FAIL", "warn": "CHECK", "skipped": "SKIPPED", "info": "INFO", "error": "ERROR"}


def report(run: Run, started: str) -> str:
    out = [f"# LIVE-A report", "", f"- Harness: {VERSION}, `tools/live_a.py`", f"- Started (UTC): {started}; ended {now_utc()}",
           f"- Workspace: {run.ws['name']} (`{run.wsid}`)", f"- Requests sent: {sum(1 for c in run.http.guard.calls if c['status'] != 'refused')}; "
           f"refused by the harness: {sum(1 for c in run.http.guard.calls if c['status'] == 'refused')}",
           f"- Receipts: {', '.join(run.receipts) if run.receipts else 'none (no write step ran)'}", "",
           "| Step | Result |", "|---|---|"]
    out += [f"| {s['title']} | {MARK.get(s['status'], s['status'])} |" for s in run.sections]
    for s in run.sections:
        out += ["", f"## {s['title']}: {MARK.get(s['status'], s['status'])}", ""]
        out += [x if x.startswith(("-", "  -", "**")) else f"{x}" for x in s["lines"]]
        if s["table"]:
            out += ["", s["table"]]
    refused = [c for c in run.http.guard.calls if c["status"] == "refused"]
    if refused:
        out += ["", "## Requests the harness refused", ""] + [f"- `{c['method']} {c['url']}`: {c['why']}" for c in refused]
    writes = [c for c in run.http.guard.calls if c["method"] not in ("GET", "HEAD") and c["status"] != "refused"
              and not any(p.search(urlsplit("https://" + c["url"]).path) for p in READ_POSTS)]
    out += ["", "## Changes sent", ""] + ([f"- `{c['method']} {c['url']}`: HTTP {c['status']}" for c in writes] or ["- none"])
    return "\n".join(out) + "\n"


def main(argv=None, send=None, tokens: Tokens | None = None, ask=input, sleep=time.sleep) -> int:
    ap = argparse.ArgumentParser(description="LIVE-A: the never-run parts, once, against one demo workspace.")
    ap.add_argument("--workspace", required=True, help="the demo workspace, by exact name or id; nothing else is reached")
    ap.add_argument("--steps", default=",".join(READ_STEPS), help=f"read steps, comma separated: {', '.join(READ_STEPS)}")
    ap.add_argument("--write", default="", help=f"write steps to run, comma separated: {', '.join(WRITE_STEPS)}")
    ap.add_argument("--target", action="append", default=[], help="apply: <item id>/<schedule id> or <model id>/refresh")
    ap.add_argument("--model", default="", help="retire: the Krusgraph item (its name or id)")
    ap.add_argument("--item", default="", help="retire-delete: the one item id to delete and recover")
    ap.add_argument("--monitor", default="", help="monitor: the drift monitor's name (default: found by its description)")
    ap.add_argument("--token-source", choices=("az", "env", "msal"), default="az")
    ap.add_argument("--tenant", default="")
    ap.add_argument("--client-id", default="", help="msal: a public client app id of your own")
    ap.add_argument("--out", default="", help="the folder for report.md, receipts and calls.json")
    ap.add_argument("--pause", action="store_true", help="wait for Enter between a write and its undo")
    a = ap.parse_args(argv)
    steps = [s for s in a.steps.split(",") if s.strip()]
    writes = [s for s in a.write.split(",") if s.strip()]
    bad = [s for s in steps if s not in READ_STEPS] + [s for s in writes if s not in WRITE_STEPS]
    if bad:
        ap.error(f"unknown step(s): {', '.join(bad)}")
    if ("retire-soft" in writes or "retire-delete" in writes) and not a.model:
        ap.error("retire-soft and retire-delete need --model")
    if tokens is None:
        get = (az_getter(a.tenant) if a.token_source == "az" else env_getter() if a.token_source == "env"
               else msal_getter(a.client_id, a.tenant))
        tokens = Tokens(get, a.tenant)
    out = Path(a.out or f"live-a-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}")
    started = now_utc()
    guard = Guard("00000000-0000-0000-0000-000000000000", send=send)
    http = Http(guard, tokens)
    with installed(guard):
        try:
            ws = resolve_workspace(http, a.workspace)
        except (Refused, RuntimeError) as e:
            print(f"Stopped: {e}", file=sys.stderr)
            return 2
        run = Run(http, ws, out, ask=ask, sleep=sleep, pause=a.pause)
        for name in steps + writes:
            try:
                if name == "token":
                    step_token(run)
                elif name == "sweep":
                    step_sweep(run)
                elif name == "care":
                    step_care(run)
                elif name == "monitor":
                    step_monitor(run, a.monitor)
                elif name == "retire":
                    step_retire(run, a.model)
                elif name == "apply":
                    step_apply(run, a.target)
                elif name == "retire-soft":
                    step_retire_soft(run, a.model)
                elif name == "retire-delete":
                    step_retire_delete(run, a.model, a.item)
            except Refused as e:
                run.section(name, "error", [f"Refused: {e}"])
            except Exception as e:  # noqa: BLE001 - one step's failure is said; the others still run
                run.section(name, "error", [f"{type(e).__name__}: {str(e)[:400]}"])
    out.mkdir(parents=True, exist_ok=True)
    text = report(run, started)
    (out / "report.md").write_text(text, encoding="utf-8")
    (out / "calls.json").write_text(json.dumps(guard.calls, indent=2), encoding="utf-8")
    print(text)
    print(f"Written: {out / 'report.md'}, {out / 'calls.json'}" + (f", {len(run.receipts)} receipt(s)" if run.receipts else ""))
    return 1 if any(s["status"] in ("fail", "error") for s in run.sections) else 0


if __name__ == "__main__":
    sys.exit(main())
