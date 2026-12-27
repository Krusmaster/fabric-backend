"""Round TBL1 (22 December 2026): a lakehouse whose SQL analytics endpoint shows fewer tables than the lakehouse holds.

Seen in a tester's tenant: a lakehouse with 5 tables, of which the workload item (and the same engine in the MCP tools
and /app) listed 2. Krusgraph reads a source's tables through its SQL analytics endpoint (INFORMATION_SCHEMA), and the
endpoint's metadata sync finds new Delta tables some time after they are written. Refreshing the endpoint in Fabric made
all 5 appear. Microsoft Learn, "SQL analytics endpoint metadata sync" (data-engineering/
sql-analytics-endpoint-metadata-sync): "The SQL analytics endpoint automatically detects the change and updates its SQL
metadata via a background process"; its section "Manual refresh" names the REST call below. A second, related case:
folders and plain Parquet or CSV files under Tables/ without a Delta log are not registered as tables at all.

So the answer no longer leaves a silent short list:

1. compare(): Fabric's own list of the lakehouse's tables against the names the endpoint showed. Microsoft Learn,
   "Tables - List Tables" (REST API, Lakehouse; updated 15 September 2026, read 22 December 2026): GET
   /v1/workspaces/{workspaceId}/lakehouses/{lakehouseId}/tables, paged (continuationUri), a page `data` of {type
   Managed | External, name, location, format}; "This API is part of a Preview release"; delegated scopes
   Lakehouse.Read.All or Lakehouse.ReadWrite.All. WB13 (server._workspace_hint) already calls it and notes that it does
   not support a lakehouse with schemas: for one (the item's properties carry defaultSchema, platforms/fabric.py) the
   comparison is skipped and the answer says so, never a guessed gap. When List Tables is refused (the token may not
   carry Lakehouse.Read.All: docs/SCOPES.md), the Tables/ folder in OneLake is listed instead where a OneLake sign-in
   exists (csn_onelake.OneLake.list, the read-only Path - List call CSN2 already uses: Learn, "Path - List", Azure Data
   Lake Storage Gen2 REST API, which OneLake serves). A folder there is a Delta table when it holds _delta_log. A folder
   or file under Tables/ that is not a Delta table is said as "not a table (no Delta log)".
2. sync(): only when the person asks (the button "Sync SQL endpoint" in the workload editor and /app, sync_sql_endpoint
   =true on list_tables and start; plan_backend says the gap), never on its own. It is IGF1's refresh (ignite.refresh: Learn, "Items -
   Refresh Sql Endpoint Metadata", POST /v1/workspaces/{ws}/sqlEndpoints/{id}/refreshMetadata, an empty body (all
   tables), 200 or 202 and a long running operation polled a bounded time; Contributor on the workspace and the
   delegated scope Item.ReadWrite.All), sent with the signed-in person's own token, and then the tables are read again.
   A refusal is said plainly: a missing scope (Fabric's errorCode InsufficientScopes, or a token whose permissions are
   known and lack it) is kind consent, a workspace role is no_access, and a sync that did not finish in time is timeout.

SEE1 (the founder's round "Why can't I see my table?", covered here): each cause is named in `causes` (CAUSES): a Delta
table not synced yet, a shortcut under Tables/ whose target cannot be read as a Delta table (Learn, "OneLake Shortcuts -
List Shortcuts", GET /v1/workspaces/{ws}/items/{id}/shortcuts?parentPath=Tables; its answer has no status, so
"cannot be read" is OneLake's Path - List of the shortcut's folder failing, or, without OneLake, Fabric not listing it as
a table), a folder under Tables/ without a Delta log, a Parquet or CSV file, and in a lakehouse with schemas the tables
of its other schemas. Sync SQL endpoint is offered whenever something is missing, and still runs only when asked; it
does not depend on KRUSGRAPH_IGNITE.

No AI, nothing deleted, nothing written but the one refresh the person asked for. Not tried against a Fabric tenant by
us: unit-tested with Fabric's answers faked (tests/test_tbl1_table_gap.py).
"""
from __future__ import annotations

from .refused_names import refused
from .hardening_c import next_page as _next_page  # SEC4c: KRUSGRAPH_PAGE_HOST, off by default

READ_ON = "22 December 2026"
FABRIC = "https://api.fabric.microsoft.com"
LIST_DOC = {"title": "Tables - List Tables (Fabric REST API, Lakehouse)",
            "url": "https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/tables/list-tables", "read": READ_ON}
SYNC_DOC = {"title": "SQL analytics endpoint metadata sync, Manual refresh",
            "url": "https://learn.microsoft.com/fabric/data-engineering/sql-analytics-endpoint-metadata-sync#manual-refresh",
            "read": READ_ON}
SHORTCUTS_DOC = {"title": "OneLake Shortcuts - List Shortcuts (Fabric REST API, Core)",
                 "url": "https://learn.microsoft.com/en-us/rest/api/fabric/core/onelake-shortcuts/list-shortcuts", "read": READ_ON}
ONELAKE_DOC = {"title": "Path - List (Azure Data Lake Storage Gen2 REST API, as OneLake serves it)",
               "url": "https://learn.microsoft.com/en-us/rest/api/storageservices/datalakestoragegen2/path/list", "read": READ_ON}
LIST_SCOPE = "Lakehouse.Read.All or Lakehouse.ReadWrite.All"
SYNC_SCOPE = "Item.ReadWrite.All"
SYNC_ROLE = "Contributor or higher on the workspace"
LABEL = "Sync SQL endpoint"
ARGUMENT = "sync_sql_endpoint"
MAX_NAMED = 25                 # names said in one sentence; the rest are counted
MAX_PAGES = 20                 # List Tables pages read at most (100 tables a page)
MAX_FOLDERS = 25               # Tables/ folders looked into for a _delta_log at most (OneLake fallback)
TIMEOUT = 10

# What the answers say; the editor, /app and the MCP answer use the same sentences.
SKIPPED = ("This lakehouse has schemas, and Fabric's own table list (Tables - List Tables) does not cover a lakehouse with "
           "schemas, so Krusgraph did not compare it with what the SQL analytics endpoint shows. If a table you expect is "
           "missing, sync the endpoint, then read again.")
NOT_READ = ("Krusgraph could not read Fabric's own list of this lakehouse's tables ({why}), so it cannot say whether the "
            "SQL analytics endpoint shows them all. If a table you expect is missing, sync the endpoint, then read again.")
NO_GAP = "All {n} Delta tables Fabric lists in this lakehouse are visible through its SQL analytics endpoint."


def _names(names: list[str]) -> str:
    shown = ", ".join(names[:MAX_NAMED])
    return shown + (f" and {len(names) - MAX_NAMED} more" if len(names) > MAX_NAMED else "")


def _text(r) -> str:
    try:
        return str(getattr(r, "text", "") or "")
    except Exception:  # noqa: BLE001
        return ""


def fabric_tables(requests, headers: dict, workspace_id: str, lakehouse_id: str) -> dict:
    """Fabric's own list of the lakehouse's tables (List Tables, every page up to MAX_PAGES): {state: listed, tables:
    [{name, format, type}]} or {state: not_read, http?, why, scope?}. GET only; nothing is raised."""
    url = f"{FABRIC}/v1/workspaces/{workspace_id}/lakehouses/{lakehouse_id}/tables?maxResults=100"
    out: list[dict] = []
    try:
        for _ in range(MAX_PAGES):
            r = requests.get(url, headers=headers, timeout=TIMEOUT)
            code = int(getattr(r, "status_code", 0) or 0)
            if code in (401, 403):
                return {"state": "not_read", "http": code, "scope": LIST_SCOPE,
                        "why": f"Fabric refused the list, HTTP {code}; it needs {LIST_SCOPE}"}
            if code != 200:
                return {"state": "not_read", "http": code, "why": f"Fabric answered HTTP {code}"}
            body = r.json() if _text(r) or getattr(r, "content", b"") else {}
            rows = body.get("data") if isinstance(body, dict) else None
            if not isinstance(rows, list):
                return {"state": "not_read", "why": "Fabric's answer had no table list"}
            out += [{"name": str(t.get("name")), "format": str(t.get("format") or ""), "type": str(t.get("type") or ""),
                     "location": str(t.get("location") or "")}      # SEE2 reads type and location; never in an answer
                    for t in rows if isinstance(t, dict) and t.get("name")]
            url = _next_page(body, url)
            if not url:
                return {"state": "listed", "tables": out}
        return {"state": "not_read", "why": f"the list is longer than {MAX_PAGES} pages"}
    except Exception as exc:  # noqa: BLE001 — no list: nothing compared, said as not read
        return {"state": "not_read", "why": f"the list could not be read ({type(exc).__name__})"}


def onelake_tables(lake) -> dict:
    """The OneLake fallback: the entries directly under Tables/ (csn_onelake.OneLake.list). {state: listed, entries:
    [{name, is_dir}]} or {state: not_read, why}. GET only."""
    if lake is None:
        return {"state": "not_read", "why": "no OneLake sign-in on this call"}
    try:
        got = lake.list("Tables")
    except Exception as exc:  # noqa: BLE001
        return {"state": "not_read", "why": str(getattr(exc, "why", "") or type(exc).__name__)[:200]}
    entries = []
    for x in got or []:
        name = str(x.get("name") or "").split("/")[-1]
        if name and not name.startswith((".", "_")):
            entries.append({"name": name, "is_dir": bool(x.get("is_dir"))})
    return {"state": "listed", "entries": entries}


def _is_delta(lake, name: str) -> bool | None:
    """Whether Tables/<name> holds a _delta_log folder; None when it cannot be read."""
    try:
        return any(str(x.get("name") or "").rstrip("/").split("/")[-1] == "_delta_log" for x in lake.list(f"Tables/{name}"))
    except Exception:  # noqa: BLE001
        return None


CAUSES = {   # SEE1 ("Why can't I see my table?"): each cause by name, the order the answer says them in
    "not_synced": "a Delta table the SQL analytics endpoint has not synced yet",
    "shortcut_unreachable": "a shortcut under Tables/ whose target could not be read as a Delta table (unreachable, no access, or not Delta)",
    "folder_no_delta": "a folder under Tables/ without a Delta log",
    "file_not_delta": "a Parquet, CSV or other file under Tables/, not a Delta table",
    "other_schema": "tables in another schema of a lakehouse with schemas",
}


def shortcuts(requests, headers: dict, workspace_id: str, item_id: str) -> list[dict] | None:
    """The shortcuts under Tables/ (Learn, "OneLake Shortcuts - List Shortcuts", REST API, Core; updated 10 November
    2026, read 22 December 2026: GET /v1/workspaces/{ws}/items/{id}/shortcuts?parentPath=..., paged; delegated scopes
    OneLake.Read.All or OneLake.ReadWrite.All; the answer names each shortcut's path, name and target, and no status).
    [{name, target}] or None when they cannot be read. GET only."""
    url = f"{FABRIC}/v1/workspaces/{workspace_id}/items/{item_id}/shortcuts?parentPath=Tables"
    out: list[dict] = []
    try:
        for _ in range(MAX_PAGES):
            r = requests.get(url, headers=headers, timeout=TIMEOUT)
            if int(getattr(r, "status_code", 0) or 0) != 200:
                return None
            body = r.json() or {}
            for x in body.get("value") or []:
                if isinstance(x, dict) and x.get("name") and str(x.get("path") or "").strip("/") == "Tables":
                    out.append({"name": str(x["name"]), "target": str(((x.get("target") or {}).get("type")) or "")})
            url = _next_page(body, url)
            if not url:
                return out
    except Exception:  # noqa: BLE001 — no shortcuts known: none is said
        return None
    return out


def compare(item: dict, visible, requests=None, headers: dict | None = None, workspace_id: str | None = None,
            lake=None, other_schemas: list[dict] | None = None) -> dict | None:
    """What Fabric lists in the lakehouse and the SQL analytics endpoint did not show, each cause by name (CAUSES).
    `visible` is the table names the endpoint showed (any case); `other_schemas` the other schemas of a lakehouse with
    schemas, [{schema, tables}], as the endpoint counts them. None for a source that is not a lakehouse. Else {state,
    words, causes, offer, ...}: state gap (Delta tables not visible yet, or shortcuts that cannot be read), not_tables
    (only entries that are not Delta tables), no_gap, skipped (a lakehouse with schemas: Fabric's list does not cover
    it) or not_read (neither Fabric's list nor OneLake could be read)."""
    if (item or {}).get("type") != "Lakehouse" or not item.get("id"):
        return None
    if item.get("schemas_enabled") is True:
        out = {"state": "skipped", "words": [SKIPPED], "offer": offer(), "sources": [LIST_DOC, SYNC_DOC], "causes": []}
        others = [x for x in other_schemas or [] if int(x.get("tables") or 0) > 0]
        if others:
            names = [f"{x['schema']} ({x['tables']})" for x in others]
            out["words"].insert(0, f"Tables in other schemas of this lakehouse: {_names(names)}. Choose that schema to read them.")
            out["causes"].append({"cause": "other_schema", "words": CAUSES["other_schema"], "names": [x["schema"] for x in others]})
        return out
    seen = {str(n).lower() for n in visible or []}
    ws = workspace_id or item.get("workspace_id") or ""
    listed = fabric_tables(requests, headers or {}, ws, item["id"]) if requests is not None else {"state": "not_read", "why": "not asked"}
    cuts = shortcuts(requests, headers or {}, ws, item["id"]) if requests is not None else None
    cut_names = {c["name"].lower(): c for c in cuts or []}
    missing: list[str] = []
    not_tables: list[dict] = []
    unreachable: list[str] = []
    delta = 0
    lake_list = onelake_tables(lake) if lake is not None else {"state": "not_read", "why": "no OneLake sign-in on this call"}
    if listed["state"] == "listed":
        read_from, docs = "fabric", [LIST_DOC, SYNC_DOC]
        known = set()
        for t in listed["tables"]:
            known.add(t["name"].lower())
            if t["format"].lower() != "delta":
                not_tables.append({"name": t["name"], "why": f"format {t['format'] or 'unknown'}, not Delta", "cause": "file_not_delta"})
                continue
            delta += 1
            if t["name"].lower() not in seen and not refused(t["name"]):   # HARDEN1: left out, said in names_left_out
                missing.append(t["name"])
        for e in lake_list.get("entries") or []:            # a folder or file Fabric did not register as a table
            n = e["name"].lower()
            if n in known or n in seen or n in cut_names:
                continue
            not_tables.append({"name": e["name"], "why": "a folder without a Delta log" if e["is_dir"] else "a file, not a table",
                               "cause": "folder_no_delta" if e["is_dir"] else "file_not_delta"})
    elif lake_list["state"] == "listed":
        known = set()
        read_from, docs = "onelake", [ONELAKE_DOC, SYNC_DOC]
        looked = 0
        for e in lake_list["entries"]:
            n = e["name"].lower()
            if n in cut_names:
                continue
            if not e["is_dir"]:
                not_tables.append({"name": e["name"], "why": "a file, not a table", "cause": "file_not_delta"})
                continue
            if n in seen or refused(n):
                delta += 1
                continue
            if looked >= MAX_FOLDERS:
                continue
            looked += 1
            is_delta = _is_delta(lake, e["name"])
            if is_delta:
                delta += 1
                missing.append(e["name"])
            elif is_delta is False:
                not_tables.append({"name": e["name"], "why": "a folder without a Delta log", "cause": "folder_no_delta"})
    else:
        if not cuts:
            return {"state": "not_read", "words": [NOT_READ.format(why=listed.get("why") or lake_list.get("why"))],
                    "why": listed.get("why"), **({"scope": listed["scope"]} if listed.get("scope") else {}),
                    "offer": offer(), "sources": [LIST_DOC, SYNC_DOC], "causes": []}
        known, read_from, docs = set(), "shortcuts", [SHORTCUTS_DOC, SYNC_DOC]
    for c in cuts or []:                                     # a shortcut under Tables/ the endpoint does not show
        n = c["name"].lower()
        if n in seen or c["name"] in missing or refused(n):
            continue
        if n in known:
            continue                                         # Fabric lists it: said above (not synced, or not Delta)
        is_delta = _is_delta(lake, c["name"]) if lake is not None else None
        if is_delta:
            missing.append(c["name"])
        elif is_delta is False:
            not_tables.append({"name": c["name"], "why": "a shortcut whose target has no Delta log", "cause": "folder_no_delta"})
        else:
            unreachable.append(c["name"])
    if cuts is not None and SHORTCUTS_DOC not in docs:
        docs = docs + [SHORTCUTS_DOC]
    words = []
    if missing:
        n = len(missing)
        words.append(f"{n} {'table' if n == 1 else 'tables'} in the lakehouse {'is' if n == 1 else 'are'} not yet visible "
                     f"through its SQL analytics endpoint: {_names(missing)}. Sync the endpoint, then read again.")
    if unreachable:
        n = len(unreachable)
        words.append(f"{n} {'shortcut' if n == 1 else 'shortcuts'} under Tables/ could not be read as a Delta table: "
                     f"{_names(unreachable)}. Its target may be unreachable, not shared with you, or not a Delta table; "
                     "open the shortcut in Fabric to check it.")
    if not_tables:
        words.append("Not a table (no Delta log): " + _names([f"{x['name']} ({x['why']})" for x in not_tables])
                     + ". Only Delta tables under Tables/ are tables in Fabric; a sync does not change that.")
    state = "gap" if missing or unreachable else "not_tables" if not_tables else "no_gap"
    if state == "no_gap":
        words.append(NO_GAP.format(n=delta))
    causes = []
    for key, names in (("not_synced", missing), ("shortcut_unreachable", unreachable),
                       ("folder_no_delta", [x["name"] for x in not_tables if x["cause"] == "folder_no_delta"]),
                       ("file_not_delta", [x["name"] for x in not_tables if x["cause"] == "file_not_delta"])):
        if names:
            causes.append({"cause": key, "words": CAUSES[key], "names": names})
    out = {"state": state, "read_from": read_from, "lakehouse_tables": delta, "visible": len(seen), "words": words,
           "causes": causes, "sources": docs}
    if state != "no_gap":                                    # SEE1: the action whenever something is missing
        out["offer"] = offer()
    if missing:
        out["missing"] = missing
    if unreachable:
        out["unreachable_shortcuts"] = unreachable
    if not_tables:
        out["not_tables"] = [{k: x[k] for k in ("name", "why")} for x in not_tables]
    from . import endpoint_cases as _see2                    # SEE2: a table written by path; off, the answer is as above
    if _see2.on() and listed["state"] == "listed":
        out = _see2.extend(out, listed["tables"], False, cut_names)
    return out


def offer() -> dict:
    """The explicit action: the button's label, the argument the MCP tools take, what it sends and what it needs."""
    return {"label": LABEL, "argument": f"{ARGUMENT}=true (list_tables or start)",
            "does": ("Asks Fabric once to sync the SQL analytics endpoint's metadata with the lakehouse's Delta tables (all "
                     "tables, no data changed), waits a bounded time, then reads the tables again."),
            "call": "POST /v1/workspaces/{workspaceId}/sqlEndpoints/{sqlEndpointId}/refreshMetadata",
            "delegated_scope": SYNC_SCOPE, "role": SYNC_ROLE}


def worth_saying(gap: dict | None, asked: bool, quiet=("no_gap", "skipped", "not_read")) -> bool:
    """Whether an answer carries the comparison: always for a gap or entries that are not tables; the quiet states only
    when the person asked for the sync (or the surface lists them, as the editor and /app do for the button)."""
    return bool(gap) and (asked or gap["state"] not in quiet)


def sync(requests, headers: dict, workspace_id: str, item: dict, scopes: set[str] | None = None, wait=None) -> dict:
    """The explicit sync, with the signed-in person's token: ignite.refresh (one POST refreshMetadata and a bounded wait),
    its outcome in plain words. {state: synced | accepted, words, ...} or {state: failed, error, kind, hint, ...}."""
    from . import ignite
    base = {"sources": [ignite.REFRESH_DOC, SYNC_DOC]}
    if (item or {}).get("type") != "Lakehouse" or not item.get("id"):
        return {"state": "failed", "kind": "bad_input", **base,
                "error": "Only a lakehouse has a SQL analytics endpoint to sync.",
                "hint": "A warehouse or SQL database shows its tables as soon as they are created."}
    if scopes is not None and SYNC_SCOPE not in scopes:
        return {"state": "failed", "kind": "consent", "scope": SYNC_SCOPE, **base,
                "error": f"Your sign-in does not carry the delegated permission {SYNC_SCOPE}, which Fabric's sync of the SQL "
                         "analytics endpoint needs, so nothing was sent.",
                "hint": (f"An administrator grants {SYNC_SCOPE} to the Krusgraph app (and consents again), or sync the endpoint "
                         "in Fabric: open the SQL analytics endpoint and choose Refresh. Then read again.")}
    r = ignite.refresh(requests, headers, workspace_id, item["id"], wait, keep_body=True)
    st = r.get("state")
    call = {k: r[k] for k in ("call", "operation") if r.get(k)}
    if st == "refreshed":
        words = "Fabric synced the SQL analytics endpoint's metadata; the tables were read again after it."
        failed = r.get("not_synced") or []
        if failed:
            words += " Not synced: " + _names([f"{x.get('table')} ({x.get('status')})" for x in failed]) + "."
        return {"state": "synced", "words": words, **({"tables": r["tables"]} if r.get("tables") else {}),
                **({"not_synced": failed} if failed else {}), **call, **base}
    if st == "accepted":
        return {"state": "accepted", **call, **base,
                "words": "Fabric accepted the sync but gave no operation to wait for; the tables were read again at once. "
                         "If one is still missing, read again in a minute."}
    if st == "refused":
        http = r.get("http")
        if http in (401, 403):
            from .server import _consent
            said = _consent({"http": http, "body": r.get("body", "")}, SYNC_SCOPE, "the sync of the SQL analytics endpoint") or {}
            if said.get("kind") == "no_access":
                said["hint"] = f"Syncing needs {SYNC_ROLE}; ask a workspace admin, or ask someone with that role to sync it."
            return {"state": "failed", **{k: v for k, v in said.items() if v is not None}, **call, **base}
        if http == 429:
            return {"state": "failed", "kind": "rate_limited", "http": http, **call, **base,
                    "error": "Fabric is busy and asked Krusgraph to wait (HTTP 429); nothing was synced.",
                    "hint": "Try Sync SQL endpoint again in a minute."}
        return {"state": "failed", "kind": "fabric_refused", "http": http, **call, **base,
                "error": f"Fabric did not sync the SQL analytics endpoint (HTTP {http}).",
                "hint": "Try again later, or open the SQL analytics endpoint in Fabric and choose Refresh."}
    if st == "timeout":
        return {"state": "failed", "kind": "timeout", **call, **base,
                "error": (f"Fabric had not finished the sync after about {ignite.POLL_SECONDS * ignite.MAX_POLLS} seconds of "
                          "waiting; it may still finish in Fabric. The tables were read again as they are now."),
                "hint": "Read again in a minute; there is no need to sync again."}
    if st == "not_sent":
        return {"state": "failed", "kind": "source_not_ready", **base,
                "error": f"Nothing was sent: {r.get('why') or 'the endpoint could not be found'}.",
                "hint": "Open the lakehouse in Fabric once so that its SQL analytics endpoint is ready, then try again."}
    if st == "failed" and r.get("why"):                     # the request itself could not be sent
        return {"state": "failed", "kind": "network", **base,
                "error": f"The sync could not be sent ({r['why']}).", "hint": "Try again."}
    return {"state": "failed", "kind": "fabric_failed", **call, **base,
            "error": f"Fabric's sync of the SQL analytics endpoint ended as {st or 'unknown'}.",
            "hint": "Open the SQL analytics endpoint in Fabric and choose Refresh, or try again later."}
