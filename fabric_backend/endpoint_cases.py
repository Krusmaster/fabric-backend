"""Round SEE2 (22 December 2026): four more known reasons a table is missing from a SQL analytics endpoint, next to
TBL1/SEE1's (table_gap.py: not synced yet, an unreachable shortcut, a folder or file under Tables/ without a Delta log,
another schema). Behind the operator switch KRUSGRAPH_SEE2, off by default: off, every answer is byte for byte as
before (tests/test_see2_endpoint_cases.py). On, the answer names one of these cases instead of leaving "sync, then read
again" as its one piece of advice.

1. written_by_path: a table Fabric lists in the lakehouse (Tables - List Tables, type External, or a location outside
   this lakehouse's Tables/ folder) whose Delta files were written by path, so the lakehouse shows it and the endpoint
   does not. Learn, "What is the SQL analytics endpoint for a lakehouse?" (data-engineering/lakehouse-sql-analytics-
   endpoint, updated 19 November 2026, read 22 December 2026): "External Delta tables created with Spark code aren't
   visible to the SQL analytics endpoint. Use shortcuts in the Tables section to make external Delta tables visible",
   and under Limitations: "Delta tables created outside of the /tables folder aren't available in the SQL analytics
   endpoint ... The tables that reference data in the /files folder in the lake aren't exposed". Learn, "Tables - List
   Tables" (REST API, Lakehouse, updated 15 September 2026): TableType is Managed or External, with a location.
   Where the sources disagree: "Troubleshoot lakehouse errors" (data-engineering/troubleshoot-lakehouse, updated 29
   September 2026) says "Lakehouses support only managed tables. External tables with CREATE TABLE ... LOCATION aren't
   supported" and advises re-registering files with saveAsTable, while List Tables returns External tables and "SQL
   analytics endpoint metadata sync" (updated 19 November 2026) says the sync "reads the Delta logs from the /Tables
   folder", which is about the folder, not the registration. So Krusgraph says the location, which every page agrees
   decides it, and names both ways out (a shortcut under Tables/, or writing it again as a table) without claiming
   which one Fabric prefers. TBL1 says such a table "not yet visible ... Sync the endpoint", which a sync does not change.

2. role_check: a OneLake security role that names a table or column that no longer exists blocks the whole sync.
   Learn, "Troubleshoot OneLake security for SQL analytics endpoints" (onelake/security/troubleshoot-onelake-security-
   for-sql-analytics-endpoints, updated 21 November 2026): "A policy referencing a deleted or renamed column, table, or
   invalid Column-Level Security (CLS) allow list blocks metadata sync until corrected", "Open the OneLake security
   panel of the source lakehouse and fix or remove any affected rules", and in Object Explorer "Security > Roles >
   Database Roles" the OLS_ roles show whether security sync ran. The roles could be read with "OneLake Data Access
   Security - List Data Access Roles" (REST API, Core, updated 10 November 2026), but it needs the delegated scope
   OneLake.Read.All or OneLake.ReadWrite.All, which the app does not have (docs/SCOPES.md). No scope is added: this
   case is a line with the click path for the person to check, said only after a sync was asked and a Delta table is
   still not visible. Krusgraph never reads or changes a role.

3. sqldb_not_mirrored: a Fabric SQL database whose SQL analytics endpoint stopped taking new tables while replication
   still says Running. Learn, "Limitations of Mirroring for SQL database" (database/sql/mirroring-limitations, updated
   6 July 2026): "The maximum number of tables that can be mirrored from one database is 1000. You can have more tables
   but any tables created beyond 1000 are skipped from mirroring", and a table with json or vector columns, a clustered
   columnstore index, a temporal or ledger history table, Always Encrypted, in-memory, graph or external tables is not
   mirrored ("Not supported" in Monitor replication). Learn, "Troubleshoot mirroring from Fabric SQL database"
   (database/sql/mirroring-troubleshooting, updated 17 February 2026): Replication tab, Monitor replication; and
   "EXEC sp_help_change_feed; The key columns to look for here are the table_name and state. Any value besides 4
   indicates a potential problem". Learn, "sys.sp_help_change_feed" (updated 10 December 2026): one result set with
   schema_name, table_name, state (1 Enabled, 2 Exporting, 3 Exported, 4 Active, 5 Disabled, 6 Pending disablement,
   7 Reseeding, 8 Reseed notified) and destination_type (2 = Fabric Mirroring); it needs CONTROL or db_owner. The SQL
   database REST API has Start and Stop Mirroring only (Learn, "Mirroring - REST API (SQLDatabase)"); the per-table
   status call exists for mirrored databases, not for a SQL database. So Krusgraph runs the procedure on the read it
   already makes (the existing Azure SQL sign-in, no new scope) and compares it with the tables it read; refused, the
   answer is the click path. Where the sources disagree: "Troubleshoot Fabric mirrored databases" (mirroring/
   troubleshooting, updated 26 July 2026) puts a table that is in OneLake but not in the endpoint down to "a delay in
   metadata sync" and a Refresh, while the SQL database pages name the 1,000-table limit and Not supported tables,
   which no Refresh changes; Krusgraph names the case it can see and says the Refresh only when it sees none.

4. sync_retry: the explicit Sync SQL endpoint (table_gap.sync, TBL1) sends one POST and no retry (checked: ignite.
   refresh has none). On, a temporary failure (HTTP 429, 500, 502, 503, 504, or a request that could not be sent) is
   sent once more after a short pause (RETRY_PAUSE, 3 seconds; TBL1's answer does not carry Fabric's Retry-After).
   Learn, "Troubleshoot lakehouse errors": "Wait a few minutes and retry the operation (many 500 errors are transient)";
   Learn, "Refresh Sql Endpoint Metadata" and "Tables - List Tables": 429 carries Retry-After. A refused sign-in or
   role (401, 403) is never retried. Two failures in a row are said as one clear message.

Not tried against a Fabric tenant: unit-tested with invented answers in the shapes Learn documents.
"""
from __future__ import annotations

import os
import time

ENV = "KRUSGRAPH_SEE2"
_ON = {"1", "true", "yes", "on"}
READ_ON = "22 December 2026"

LAKEHOUSE_DOC = {"title": "What is the SQL analytics endpoint for a lakehouse? (Limitations)",
                 "url": "https://learn.microsoft.com/fabric/data-engineering/lakehouse-sql-analytics-endpoint#limitations",
                 "read": READ_ON}
TROUBLESHOOT_LH_DOC = {"title": "Troubleshoot lakehouse errors in Data Engineering",
                       "url": "https://learn.microsoft.com/fabric/data-engineering/troubleshoot-lakehouse", "read": READ_ON}
ROLE_DOC = {"title": "Troubleshoot OneLake security for SQL analytics endpoints (Security sync appears stuck)",
            "url": "https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints",
            "read": READ_ON}
ROLES_API_DOC = {"title": "OneLake Data Access Security - List Data Access Roles (REST API, Core)",
                 "url": "https://learn.microsoft.com/rest/api/fabric/core/onelake-data-access-security/list-data-access-roles",
                 "read": READ_ON}
SQLDB_LIMITS_DOC = {"title": "Limitations of Mirroring for SQL database",
                    "url": "https://learn.microsoft.com/fabric/database/sql/mirroring-limitations", "read": READ_ON}
SQLDB_TROUBLESHOOT_DOC = {"title": "Troubleshoot mirroring from Fabric SQL database",
                          "url": "https://learn.microsoft.com/fabric/database/sql/mirroring-troubleshooting", "read": READ_ON}
CHANGE_FEED_DOC = {"title": "sys.sp_help_change_feed (Transact-SQL)",
                   "url": "https://learn.microsoft.com/sql/relational-databases/system-stored-procedures/sp-help-change-feed?view=fabric-sqldb",
                   "read": READ_ON}

ROLES_SCOPE = "OneLake.Read.All"
MIRROR_LIMIT = 1000
ACTIVE = 4
STATES = {1: "enabled", 2: "exporting", 3: "exported", 4: "active", 5: "disabled", 6: "pending disablement",
          7: "reseeding", 8: "reseed notified"}
FEED_SQL = "SET NOCOUNT ON; EXEC sys.sp_help_change_feed;"
COUNT_SQL = "SELECT COUNT(*) AS n FROM sys.tables WHERE is_ms_shipped = 0"
RETRY_CODES = (429, 500, 502, 503, 504)
RETRY_PAUSE = 3.0              # seconds before the second try of the sync
MAX_NAMED = 25
_sleep = time.sleep            # patched by the tests

CAUSES = {
    "written_by_path": "a table whose Delta files were written by path outside Tables/, so the lakehouse lists it and the SQL analytics endpoint does not",
    "role_check": "a OneLake security role that names a table or column that no longer exists, which stops the whole sync",
    "sqldb_not_mirrored": "a SQL database table that mirroring does not copy to OneLake, although replication says Running",
}

# The sentences a beginner reads; the editor, /app and the MCP answer use these same ones.
BY_PATH = ("{n} {tables} in the lakehouse {are} stored outside its Tables/ folder: {names}. The lakehouse lists {them} "
           "because {they} {were} written by path (an external table), but the SQL analytics endpoint only shows Delta "
           "tables under Tables/, so a sync does not change it. Add a shortcut under Tables/ to {it_them}, or write {it_them} "
           "again as a table (saveAsTable), then read again.")
ROLE_LINE = ("A table is still missing after the sync. One known cause Krusgraph cannot read with its permissions: a "
             "OneLake security role that names a table or column that was renamed or dropped stops the whole sync. "
             "To check: open the lakehouse in Fabric, choose Manage OneLake security, and look in each role for a table "
             "or column that no longer exists; fix or remove it, then sync again. In the SQL analytics endpoint, "
             "Security > Roles > Database Roles shows roles named OLS_ once the security sync has run.")
SQLDB_LIMIT = ("{n} {tables} in this SQL database {are} not mirrored to OneLake, so its SQL analytics endpoint cannot show "
               "{them}, although replication can still say Running: {names}. The database has {total} tables and Fabric "
               "mirrors at most 1,000 per database; tables created beyond that are skipped. Drop or move tables you do not "
               "need, then check Replication > Monitor replication.")
SQLDB_UNSUPPORTED = ("{n} {tables} in this SQL database {are} not mirrored to OneLake, so its SQL analytics endpoint cannot "
                     "show {them}, although replication can still say Running: {names}. Mirroring skips some tables, for "
                     "example with json or vector columns, a clustered columnstore index or a temporal history table. "
                     "Open the database in Fabric, Replication > Monitor replication: a table marked Not supported "
                     "says why.")
SQLDB_STATE = ("Mirroring of {names} is not active (sp_help_change_feed state: {states}), so the SQL analytics endpoint "
               "may not show {it_them} or {its_their} latest rows. Open the database in Fabric, Replication > Monitor "
               "replication, to see the table's status.")
SQLDB_NOT_READ = ("Krusgraph could not read this SQL database's mirroring list ({why}); sp_help_change_feed needs db_owner "
                  "or CONTROL on the database. If a table is missing from its SQL analytics endpoint although replication "
                  "says Running: open the database in Fabric, Replication > Monitor replication, and look for tables "
                  "marked Not supported; Fabric mirrors at most 1,000 tables per database.")
SQLDB_ALL_ACTIVE = ("All {n} tables Krusgraph read in this schema are mirrored and active. If one is still missing from the "
                    "SQL analytics endpoint, open the endpoint in Fabric and choose Refresh.")
SYNC_TWICE = ("Fabric's sync of the SQL analytics endpoint failed twice in a row ({first}, then {second}); Krusgraph "
              "tried again once after a short pause. Nothing in your data changed. Wait a few minutes and choose Sync "
              "SQL endpoint again, or open the SQL analytics endpoint in Fabric and choose Refresh.")
SYNC_SECOND = "The first try failed for a temporary reason ({first}); the second try, after a short pause, went through."


def on(environ=None) -> bool:
    """KRUSGRAPH_SEE2, read at every call. Off by default."""
    return (environ if environ is not None else os.environ).get(ENV, "").strip().lower() in _ON


def _names(names: list[str]) -> str:
    shown = ", ".join(names[:MAX_NAMED])
    return shown + (f" and {len(names) - MAX_NAMED} more" if len(names) > MAX_NAMED else "")


def _plural(n: int) -> dict:
    one = n == 1
    return {"tables": "table" if one else "tables", "are": "is" if one else "are", "them": "it" if one else "them",
            "they": "it" if one else "they", "were": "was" if one else "were", "it_them": "it" if one else "them",
            "its_their": "its" if one else "their"}


# ------------------------------------------------------------------ 1. written by path -------------------------------------

def written_by_path(table: dict) -> bool:
    """A table from Tables - List Tables whose files are not under a Tables/ folder: type External, or a location without
    /Tables/ in it (Files/, another storage account). A location is not compared by lakehouse id: OneLake also writes
    it by name (<lakehouse>.Lakehouse/Tables/...), and a guess would move a table that is only not synced yet."""
    if str(table.get("type") or "").lower() == "external":
        return True
    loc = str(table.get("location") or "").replace("\\", "/").lower()
    return bool(loc) and "/tables/" not in loc


def by_path_words(names: list[str]) -> str:
    return BY_PATH.format(n=len(names), names=_names(names), **_plural(len(names)))


def split_by_path(listed: list[dict], missing: list[str], shortcuts=()) -> tuple[list[str], list[str]]:
    """TBL1's `missing` (Delta tables Fabric lists and the endpoint does not show) split into (still not synced,
    written by path), from the type and location List Tables gave for each. A shortcut under Tables/ is never said as
    written by path (List Tables may call it External; TBL1 has its own cause for it)."""
    where = {str(t.get("name") or "").lower(): t for t in listed or []}
    cuts = {str(c).lower() for c in shortcuts or ()}
    path, rest = [], []
    for n in missing:
        (path if n.lower() not in cuts and written_by_path(where.get(n.lower()) or {}) else rest).append(n)
    return rest, path


# ------------------------------------------------------------------ 2. a role that points at a missing table -------------

def role_line(gap: dict | None, asked: bool) -> bool:
    """Whether the answer adds the OneLake security line: only when a sync was asked and a Delta table is still not
    visible after it (a table written by path, a file or a folder has its own cause and never triggers it)."""
    return bool(asked and gap and gap.get("missing"))


# ------------------------------------------------------------------ 3. SQL database mirroring -----------------------------

def read_feed(execute) -> dict:
    """sp_help_change_feed and the database's table count, on the connection the read already has. Read-only; never
    raises. {state: read, rows: [{schema, table, state}], total} or {state: not_read, why}."""
    try:
        rows = execute(FEED_SQL) or []
    except Exception as exc:  # noqa: BLE001 — refused (no db_owner) or not available: said as not read
        text = str(exc)
        why = "permission denied" if ("229" in text or "permission" in text.lower()) else type(exc).__name__
        return {"state": "not_read", "why": why}
    out = []
    for r in rows:
        if not isinstance(r, dict) or not r.get("table_name"):
            continue
        dest = r.get("destination_type")
        if dest is not None and str(dest) != "2":                 # 2 = Fabric Mirroring; Synapse Link and CES are not
            continue
        try:
            st = int(r.get("state"))
        except (TypeError, ValueError):
            st = None
        out.append({"schema": str(r.get("schema_name") or "dbo"), "table": str(r["table_name"]), "state": st})
    total = None
    try:
        got = execute(COUNT_SQL) or []
        total = int((got[0] or {}).get("n")) if got else None
    except Exception:  # noqa: BLE001
        total = None
    return {"state": "read", "rows": out, "total": total}


def sqldb_gap(feed: dict | None, schema: str, visible: list[str], asked: bool = False) -> dict | None:
    """Case 3 for a Fabric SQL database: the tables Krusgraph read in `schema` against the change feed. None when nothing
    is to be said (no read happened, or all active and nothing asked)."""
    if not feed:
        return None
    docs = [SQLDB_LIMITS_DOC, SQLDB_TROUBLESHOOT_DOC, CHANGE_FEED_DOC]
    if feed.get("state") != "read":
        if not asked:
            return None
        return {"state": "not_read", "words": [SQLDB_NOT_READ.format(why=feed.get("why") or "refused")], "causes": [],
                "sources": docs}
    sch = (schema or "dbo").lower()
    feed_tables = {r["table"].lower(): r for r in feed.get("rows") or [] if r["schema"].lower() == sch}
    not_mirrored = [n for n in visible or [] if n.lower() not in feed_tables]
    inactive = [(n, feed_tables[n.lower()]["state"]) for n in visible or []
                if n.lower() in feed_tables and feed_tables[n.lower()]["state"] not in (ACTIVE, None)]
    words, causes = [], []
    total = feed.get("total")
    if not_mirrored:
        p = _plural(len(not_mirrored))
        if isinstance(total, int) and total > MIRROR_LIMIT:
            words.append(SQLDB_LIMIT.format(n=len(not_mirrored), names=_names(not_mirrored), total=f"{total:,}", **p))
            reason = "limit"
        else:
            words.append(SQLDB_UNSUPPORTED.format(n=len(not_mirrored), names=_names(not_mirrored), **p))
            reason = "not_supported"
        causes.append({"cause": "sqldb_not_mirrored", "words": CAUSES["sqldb_not_mirrored"], "names": not_mirrored,
                       "reason": reason})
    if inactive:
        names = [n for n, _ in inactive]
        states = ", ".join(f"{n} {st} ({STATES.get(st, 'unknown')})" for n, st in inactive[:MAX_NAMED])
        words.append(SQLDB_STATE.format(names=_names(names), states=states, **_plural(len(names))))
        causes.append({"cause": "sqldb_not_mirrored", "words": CAUSES["sqldb_not_mirrored"], "names": names,
                       "reason": "not_active"})
    if not words:
        if not asked:
            return None
        return {"state": "no_gap", "words": [SQLDB_ALL_ACTIVE.format(n=len(visible or []))], "causes": [], "sources": docs}
    out = {"state": "gap", "words": words, "causes": causes, "sources": docs, "visible": len(visible or [])}
    if isinstance(total, int):
        out["database_tables"] = total
    return out


# ------------------------------------------------------------------ the lakehouse answer, extended -------------------------

def extend(gap: dict | None, listed: list[dict] | None, asked: bool, shortcuts=()) -> dict | None:
    """TBL1's comparison with cases 1 and 2 added (switch on). `listed` is List Tables' rows when Fabric's list was
    read. Returns a new dict; TBL1's own keys keep their meaning, except that a table written by path moves out of
    `missing` (not synced) into `written_by_path`."""
    if not gap or gap.get("state") in ("skipped",):
        return gap
    out = {**gap, "words": list(gap.get("words") or []), "causes": [dict(c) for c in gap.get("causes") or []],
           "sources": list(gap.get("sources") or [])}
    missing = list(gap.get("missing") or [])
    if listed and missing:
        rest, path = split_by_path(listed, missing, shortcuts)
        if path:
            old = [w for w in out["words"] if "not yet visible through its SQL analytics endpoint" in w]
            for w in old:
                out["words"].remove(w)
            add = []
            if rest:
                from .table_gap import _names as tbl_names
                n = len(rest)
                add.append(f"{n} {'table' if n == 1 else 'tables'} in the lakehouse {'is' if n == 1 else 'are'} not yet "
                           f"visible through its SQL analytics endpoint: {tbl_names(rest)}. Sync the endpoint, then read again.")
            add.append(by_path_words(path))
            out["words"] = add + out["words"]
            out["causes"] = [c for c in out["causes"] if c.get("cause") != "not_synced"]
            front = ([{"cause": "not_synced", "words": _tbl_cause("not_synced"), "names": rest}] if rest else []) + \
                    [{"cause": "written_by_path", "words": CAUSES["written_by_path"], "names": path}]
            out["causes"] = front + out["causes"]
            out["written_by_path"] = path
            if rest:
                out["missing"] = rest
            else:
                out.pop("missing", None)
            for d in (LAKEHOUSE_DOC, TROUBLESHOOT_LH_DOC):
                if d not in out["sources"]:
                    out["sources"].append(d)
    if role_line(out, asked):
        out["words"].append(ROLE_LINE)
        out["causes"].append({"cause": "role_check", "words": CAUSES["role_check"], "names": [],
                              "check": "Fabric portal: the lakehouse > Manage OneLake security > each role's tables and columns",
                              "not_read": f"reading the roles needs {ROLES_SCOPE}, which Krusgraph does not ask for"})
        for d in (ROLE_DOC, ROLES_API_DOC):
            if d not in out["sources"]:
                out["sources"].append(d)
    return out


def _tbl_cause(key: str) -> str:
    from .table_gap import CAUSES as TBL
    return TBL[key]


# ------------------------------------------------------------------ 4. the sync, tried once more -------------------------

def _temporary(r: dict) -> bool:
    if r.get("state") != "failed":
        return False
    if r.get("kind") in ("rate_limited", "network"):
        return True
    return r.get("kind") == "fabric_refused" and r.get("http") in RETRY_CODES


def _said(r: dict) -> str:
    return f"HTTP {r['http']}" if r.get("http") else (r.get("kind") or "failed")


def sync(do_sync, pause: float | None = None, sleep=None) -> dict:
    """table_gap.sync with one more try after a short pause when the first fails for a temporary reason. `do_sync` is a
    function of no arguments that sends the sync once (table_gap.sync with its arguments bound)."""
    wait = sleep or _sleep
    first = do_sync()
    if not _temporary(first):
        return first
    wait(RETRY_PAUSE if pause is None else pause)
    second = do_sync()
    tries = [_said(first), _said(second) if second.get("state") == "failed" else second.get("state")]
    if second.get("state") == "failed":
        return {**second, "tries": 2, "tried": tries, "error": SYNC_TWICE.format(first=_said(first), second=_said(second)),
                "hint": "Wait a few minutes, then choose Sync SQL endpoint again.",
                "sources": list(second.get("sources") or []) + [TROUBLESHOOT_LH_DOC]}
    words = (second.get("words") or "").strip()
    return {**second, "tries": 2, "tried": tries,
            "words": (SYNC_SECOND.format(first=_said(first)) + (" " + words if words else "")).strip()}
