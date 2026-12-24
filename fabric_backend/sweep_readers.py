"""Round SW2 (Krusgraph Sweep, first build): who reads a SQL endpoint, from Query Insights. Read-only.

For one lakehouse SQL analytics endpoint or warehouse, two statements on `queryinsights.exec_requests_history` over a
window (1 to 30 days; Query Insights keeps 30) group the statements by login_name and program_name (one "reader"),
by day and hour, and by query shape (query_hash and label). The answer reports, per reader: statements and CPU and
elapsed seconds per day, first and last seen, the hours of the day and the weekend days with statements; the heaviest
shapes with their command text, literals masked; and rule R1, "background load with no users", when its counted
condition holds. Rows without a login_name are kept apart from the users' rows ("no login").

Rule R1 (the SW1 design, section 3.2), as fixed thresholds, no AI, the same answer twice on the same rows:
- a reader is *steady* when it has statements on at least STEADY_MIN_DAYS days, on at least STEADY_DAY_SHARE of the
  days from its first to its last day, in at least STEADY_HOURS of the 24 hours of the day, and on a Saturday or a
  Sunday whenever its days include one;
- R1 holds for the endpoint when there is at least one steady reader and the steady readers together sign in as at
  most R1_MAX_LOGINS login names (a reader without a login counts none) or come from one program_name.
The design's last condition, "nothing else Krusgraph can see explains it" (lineage, schedules), is not checked here:
the answer says so in `cannot_see` and on the finding.

What it never does: change anything, state money, convert CPU time to capacity units, or read the Capacity Metrics app.
The two statements are themselves billable and wake an idle endpoint; the answer says how many it ran.

Sources (MicrosoftDocs/fabric-docs at 0374a4d, 23 November 2026): data-warehouse/query-insights.md (30 days; only
queries run in a user's context, system queries are not stored; Contributor or higher; up to 15 minutes before a
completed query appears; query_hash and label), data-warehouse/configure-custom-sql-pools-api.md (program_name in
exec_requests_history), data-warehouse/usage-reporting.md (allocated_cpu_time_ms / 1000 as vCore seconds, no
conversion to CU; queries on system views are billable).
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

FLAG = "KRUSGRAPH_SWEEP"                 # the tool is registered only when the operator sets it (off by default)
_ON = {"1", "true", "yes", "on"}
VIEW = "queryinsights.exec_requests_history"
KRUSGRAPH_PROGRAM = "Krusgraph"         # the APP name Krusgraph's own SQL connections carry once they name themselves
MAX_DAYS = 30                            # Query Insights keeps 30 days
PATTERN_ROWS = 5000                      # cap on (day, hour, reader) rows read
TOP_SHAPES = 25                          # the heaviest query shapes read, by CPU time
SHAPES_SHOWN = 10
COMMAND_CHARS = 400
STEADY_HOURS = 20                        # of the 24 hours of the day
STEADY_DAY_SHARE = 0.8                   # of the days from the reader's first to its last day
STEADY_MIN_DAYS = 3
R1_MAX_LOGINS = 2
NO_LOGIN = "(no login)"
NO_PROGRAM = "(none)"

NO_MONEY = ("No amount is stated: Krusgraph has not measured one. CPU time is not capacity units, and on a provisioned "
            "capacity less load lowers consumption, not the bill, until someone pauses the capacity or picks a smaller "
            "SKU.")

CANNOT_SEE = (
    "System load (\"Run by System\" in the Capacity Metrics app): Query Insights stores only queries run in a user's "
    "context, not system queries.",
    "Capacity units: allocated_cpu_time_ms is CPU time, not CU. The CU per item is only in the Capacity Metrics app.",
    "Why an app queries the endpoint, and whether anyone needs its answers.",
    "Statements older than the window (Query Insights keeps 30 days) and those of the last 15 minutes or so (a completed "
    "query can take that long to appear).",
    "Other items and other workspaces on the same capacity.",
    "Whether something else Krusgraph can see explains the load (an API for GraphQL, a semantic model or a data agent "
    "that reads the endpoint): not checked with source=, so R1 is shown without that last condition of the rule; "
    "cost_sweep without source checks it.",
)


def on(environ=None) -> bool:
    """KRUSGRAPH_SWEEP: register cost_sweep. Read at import."""
    import os
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def window(days: int, now: datetime | None = None) -> tuple[datetime, datetime, int]:
    """The window [start, end) in UTC, whole minutes, days clamped to 1-30."""
    days = max(1, min(int(days), MAX_DAYS))
    end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(tzinfo=None, second=0, microsecond=0)
    return end - timedelta(days=days), end, days


def _ts(v: datetime) -> str:
    return v.strftime("%Y-%m-%dT%H:%M:%S")


def pattern_sql(start: datetime, end: datetime) -> str:
    """Statements per (day, hour, login_name, program_name) in the window. T-SQL, one statement."""
    return (f"SELECT TOP ({PATTERN_ROWS}) CAST(start_time AS date) AS day, DATEPART(hour, start_time) AS hour, "
            "login_name, program_name, COUNT(*) AS statements, "
            "SUM(CAST(allocated_cpu_time_ms AS bigint)) AS cpu_ms, SUM(CAST(total_elapsed_time_ms AS bigint)) AS elapsed_ms, "
            "MIN(start_time) AS first_seen, MAX(end_time) AS last_seen "
            f"FROM {VIEW} WHERE start_time >= '{_ts(start)}' AND start_time < '{_ts(end)}' "
            "GROUP BY CAST(start_time AS date), DATEPART(hour, start_time), login_name, program_name "
            "ORDER BY cpu_ms DESC")


def shapes_sql(start: datetime, end: datetime) -> str:
    """The heaviest query shapes (query_hash and label) per reader in the window, with one command text each."""
    return (f"SELECT TOP ({TOP_SHAPES}) login_name, program_name, query_hash, label, COUNT(*) AS statements, "
            "SUM(CAST(allocated_cpu_time_ms AS bigint)) AS cpu_ms, SUM(CAST(total_elapsed_time_ms AS bigint)) AS elapsed_ms, "
            "MIN(start_time) AS first_seen, MAX(end_time) AS last_seen, "
            f"MAX(CAST(LEFT(command, {COMMAND_CHARS}) AS varchar({COMMAND_CHARS}))) AS command "
            f"FROM {VIEW} WHERE start_time >= '{_ts(start)}' AND start_time < '{_ts(end)}' "
            "GROUP BY login_name, program_name, query_hash, label "
            "ORDER BY cpu_ms DESC")


_STRING = re.compile(r"N?'(?:[^']|'')*'")
_OPEN_STRING = re.compile(r"N?'.*\Z", re.S)   # REV: a literal LEFT(command, COMMAND_CHARS) cut before its closing quote
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")
_GUIDISH = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")


def command_shape(text) -> str:
    """The command with its literals masked (strings, numbers, GUIDs as ?) and its whitespace collapsed: the shape of the
    statement, never a value from it."""
    s = _GUIDISH.sub("?", str(text or ""))
    s = _STRING.sub("?", s)
    s = _OPEN_STRING.sub("?", s)                         # what is left after an opening quote is a value, cut off
    s = _NUMBER.sub("?", s)
    s = " ".join(s.split())
    return s[:200] + ("…" if len(s) > 200 else "")


def _blank(v) -> bool:
    return v is None or str(v).strip() == ""


def _day(v) -> str:
    return v.isoformat()[:10] if isinstance(v, (date, datetime)) else str(v)[:10]


def _iso(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.replace(microsecond=0).isoformat(timespec="seconds")
    return str(v).replace(" ", "T")[:19]


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _sec(ms: float) -> float:
    return round(ms / 1000.0, 1)


def reader_key(login, program) -> tuple[str, str]:
    return (NO_LOGIN if _blank(login) else str(login), NO_PROGRAM if _blank(program) else str(program))


def kind(login: str, program: str) -> str:
    """krusgraph (Krusgraph's own connections), no_login (system-generated: no login_name) or user."""
    if program.lower() == KRUSGRAPH_PROGRAM.lower():
        return "krusgraph"
    return "no_login" if login == NO_LOGIN else "user"


def _weekend(d: str) -> bool:
    return date.fromisoformat(d).weekday() >= 5


def readers(rows: list[dict]) -> list[dict]:
    """The pattern rows grouped per reader (login_name, program_name), heaviest CPU first, with the steady test."""
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        groups[reader_key(r.get("login_name"), r.get("program_name"))].append(r)
    out = []
    for (login, program), rs in groups.items():
        per_day: dict[str, list[float]] = defaultdict(lambda: [0, 0.0, 0.0])
        hours = [0] * 24
        for r in rs:
            d = per_day[_day(r.get("day"))]
            n = int(_num(r.get("statements")))
            d[0] += n
            d[1] += _num(r.get("cpu_ms"))
            d[2] += _num(r.get("elapsed_ms"))
            h = int(_num(r.get("hour")))
            if 0 <= h < 24:
                hours[h] += n
        days = sorted(per_day)
        first, last = date.fromisoformat(days[0]), date.fromisoformat(days[-1])
        span = [first + timedelta(days=i) for i in range((last - first).days + 1)]
        weekend_in_span = sum(1 for d in span if d.weekday() >= 5)
        weekend_active = sum(1 for d in days if _weekend(d))
        statements = sum(v[0] for v in per_day.values())
        cpu = sum(v[1] for v in per_day.values())
        elapsed = sum(v[2] for v in per_day.values())
        hours_active = sum(1 for h in hours if h)
        day_share = len(days) / len(span)
        steady = (len(days) >= STEADY_MIN_DAYS and day_share >= STEADY_DAY_SHARE and hours_active >= STEADY_HOURS
                  and (weekend_in_span == 0 or weekend_active > 0))
        out.append({
            "login_name": login, "program_name": program, "kind": kind(login, program),
            "statements": statements, "cpu_seconds": _sec(cpu), "elapsed_seconds": _sec(elapsed),
            "days_with_statements": len(days), "days_from_first_to_last": len(span),
            "statements_per_day": round(statements / len(days), 1),
            "cpu_seconds_per_day": _sec(cpu / len(days)),
            "first_seen": min((_iso(r.get("first_seen")) for r in rs if r.get("first_seen") is not None), default=None),
            "last_seen": max((_iso(r.get("last_seen")) for r in rs if r.get("last_seen") is not None), default=None),
            "hours_of_day_with_statements": hours_active,
            "weekend_days_with_statements": weekend_active,
            "statements_by_hour_utc": hours,
            "per_day": [{"day": d, "statements": int(per_day[d][0]), "cpu_seconds": _sec(per_day[d][1]),
                         "elapsed_seconds": _sec(per_day[d][2])} for d in days],
            "pattern": "steady" if steady else "occasional",
        })
    out.sort(key=lambda r: (-r["cpu_seconds"], -r["statements"], r["login_name"], r["program_name"]))
    return out


def shapes(rows: list[dict]) -> list[dict]:
    """The heaviest query shapes, literals masked."""
    out = []
    for r in rows:
        login, program = reader_key(r.get("login_name"), r.get("program_name"))
        out.append({"login_name": login, "program_name": program, "kind": kind(login, program),
                    "query_hash": None if _blank(r.get("query_hash")) else str(r.get("query_hash")),
                    "label": None if _blank(r.get("label")) else str(r.get("label")),
                    "statements": int(_num(r.get("statements"))), "cpu_seconds": _sec(_num(r.get("cpu_ms"))),
                    "elapsed_seconds": _sec(_num(r.get("elapsed_ms"))),
                    "first_seen": _iso(r.get("first_seen")), "last_seen": _iso(r.get("last_seen")),
                    "command_shape": command_shape(r.get("command"))})
    out.sort(key=lambda s: (-s["cpu_seconds"], -s["statements"], s["login_name"], s["program_name"], s["query_hash"] or ""))
    return out


def r1(found: list[dict], shown_shapes: list[dict]) -> dict | None:
    """Rule R1, "background load with no users", or None when its counted condition does not hold."""
    steady = [r for r in found if r["pattern"] == "steady"]
    if not steady:
        return None
    logins = sorted({r["login_name"] for r in steady if r["login_name"] != NO_LOGIN})
    programs = sorted({r["program_name"] for r in steady})
    if len(logins) > R1_MAX_LOGINS and len(programs) > 1:
        return None
    others = [r for r in found if r["pattern"] != "steady" and r["kind"] == "user"]
    statements = sum(r["statements"] for r in steady)
    cpu = sum(r["cpu_seconds"] for r in steady)
    total_cpu = sum(r["cpu_seconds"] for r in found) or 0.0
    total_statements = sum(r["statements"] for r in found) or 0
    days = max(r["days_with_statements"] for r in steady)
    keys = {(r["login_name"], r["program_name"]) for r in steady}
    who = "; ".join(("without a login" if r["login_name"] == NO_LOGIN else f"as login {r['login_name']}")
                    + f", program {r['program_name']}" for r in steady)
    own = [r for r in steady if r["kind"] == "krusgraph"]
    if own and len(own) == len(steady):
        step = ("These are Krusgraph's own statements (program_name Krusgraph). Check which schedule or app calls Krusgraph "
                "this often.")
    else:
        step = (f"Name the source: find the app, notebook, pipeline or service that connects {who}, then switch it off "
                "or change how often it queries. Krusgraph changes nothing.")
    return {
        "rule": "R1", "title": "Background load with no users", "class": "A", "basis": "counted",
        "condition": (f"Statements on at least {int(STEADY_DAY_SHARE * 100)}% of the days from first to last (at least "
                      f"{STEADY_MIN_DAYS}), in at least {STEADY_HOURS} of the 24 hours, and on weekend days, from at most "
                      f"{R1_MAX_LOGINS} login names or one program_name."),
        "not_checked": ("Whether something else Krusgraph can see (lineage, schedules) explains the load: cost_sweep "
                        "without source checks it."),
        "readers": [{"login_name": r["login_name"], "program_name": r["program_name"], "kind": r["kind"],
                     "statements_per_day": r["statements_per_day"], "cpu_seconds_per_day": r["cpu_seconds_per_day"],
                     "first_seen": r["first_seen"], "last_seen": r["last_seen"],
                     "hours_of_day_with_statements": r["hours_of_day_with_statements"],
                     "weekend_days_with_statements": r["weekend_days_with_statements"]} for r in steady],
        "evidence": {
            "statements": statements, "cpu_seconds": round(cpu, 1),
            "share_of_statements": round(statements / total_statements, 3) if total_statements else None,
            "share_of_cpu": round(cpu / total_cpu, 3) if total_cpu else None,
            "days_with_statements": days,
            "heaviest_shapes": [s for s in shown_shapes if (s["login_name"], s["program_name"]) in keys][:3],
            "other_user_readers": len(others),
            "source": VIEW,
        },
        "frees": {"statements_per_day": round(sum(r["statements_per_day"] for r in steady), 1),
                  "cpu_seconds_per_day": round(sum(r["cpu_seconds_per_day"] for r in steady), 1),
                  "level": "load measured (CPU time, not CU)", "money": NO_MONEY},
        "next_step": step,
        "cannot_see": ["System load the Capacity Metrics app shows as \"Run by System\".",
                       "Capacity units for this load.",
                       "Why the reader queries, and whether anyone uses the answers."],
    }


def sweep(execute, item: dict, days: int = MAX_DAYS, now: datetime | None = None) -> dict:
    """Who reads this endpoint: the two statements, then the answer (see the module docstring). `execute` runs one
    statement and returns a list of dicts."""
    start, end, days = window(days, now)
    pattern_rows = execute(pattern_sql(start, end))
    shape_rows = execute(shapes_sql(start, end))
    found = readers(pattern_rows)
    top = shapes(shape_rows)
    shown = top[:SHAPES_SHOWN]
    finding = r1(found, top)
    cannot = list(CANNOT_SEE)
    if not any(r["kind"] == "krusgraph" for r in found):
        cannot.append("Krusgraph's own share: no statement in the window carries program_name Krusgraph. Connections "
                      "Krusgraph opened before it named them carry the driver's default name and look like any other "
                      "client's.")
    if len(pattern_rows) >= PATTERN_ROWS:
        cannot.append(f"Hours beyond the first {PATTERN_ROWS} (day, hour, reader) rows by CPU time: the window was cut.")
    if len(top) > SHAPES_SHOWN:
        cannot.append(f"Query shapes beyond the {SHAPES_SHOWN} heaviest of the {len(top)} read (and any beyond the "
                      f"{TOP_SHAPES} read).")
    statements = sum(r["statements"] for r in found)
    out = {
        "source": {"name": item.get("displayName") or item.get("name"), "type": item.get("type")},
        "window": {"from": _ts(start) + "Z", "to": _ts(end) + "Z", "days": days},
        "read": {"view": VIEW, "statements_run": 2,
                 "note": ("This sweep ran 2 statements on the endpoint. They are billable, wake an idle endpoint and show "
                          "in Query Insights within about 15 minutes.")},
        "summary": {"statements": statements, "cpu_seconds": round(sum(r["cpu_seconds"] for r in found), 1),
                    "elapsed_seconds": round(sum(r["elapsed_seconds"] for r in found), 1),
                    "readers": len(found),
                    "user_readers": sum(1 for r in found if r["kind"] == "user"),
                    "no_login_readers": sum(1 for r in found if r["kind"] == "no_login"),
                    "krusgraph_statements": sum(r["statements"] for r in found if r["kind"] == "krusgraph"),
                    "steady_readers": sum(1 for r in found if r["pattern"] == "steady")},
        "findings": [finding] if finding else [],
        "readers": found,
        "shapes": shown,
        "cannot_see": cannot,
        "money": NO_MONEY,
    }
    if not found:
        out["empty"] = (f"No statement in Query Insights from {_ts(start)}Z to {_ts(end)}Z: nothing queried the endpoint "
                        "in a user's context in this window, or it is newer than the window, or its statements have not "
                        "appeared yet. System load is not stored in Query Insights, so the Capacity Metrics app can still "
                        "show some.")
    return out


# ------------------------------------------------------------------ errors -------------------------------------------

_NO_ACCESS = re.compile(r"permission was denied|permission denied|does not have permission|not have permission|"
                        r"access (?:is )?denied|\(229\)|\(230\)", re.I)
_NO_VIEW = re.compile(r"invalid object name '?(?:queryinsights\.)?exec_requests_history|invalid object name 'queryinsights", re.I)


def no_access(exc: BaseException) -> dict | None:
    """The answer for a read Query Insights refused, or None for any other error (the tool's usual handling)."""
    text = str(exc)
    if _NO_ACCESS.search(text):
        why = "The signed-in account may not read Query Insights on this endpoint."
    elif _NO_VIEW.search(text):
        why = "The endpoint has no Query Insights views this account can see."
    else:
        return None
    return {"error": why + " Nothing was read.", "kind": "no_access",
            "hint": ("Query Insights needs the Contributor role or higher on the workspace (Microsoft Learn, Query "
                     "Insights). Ask a workspace admin for Contributor, or have someone who has it run the sweep. Viewer "
                     "is enough for Krusgraph's other read tools, not for this one."),
            "cannot_see": list(CANNOT_SEE[:2]) + ["Every reader of this endpoint: Query Insights could not be read."]}


def unsupported(item: dict) -> dict | None:
    """Query Insights is in a warehouse and a SQL analytics endpoint only (a Fabric SQL database has none)."""
    if item.get("type") == "SQLDatabase":
        return {"error": f"{item.get('displayName') or 'This source'} is a Fabric SQL database, which has no Query Insights.",
                "kind": "unsupported",
                "hint": "Point the sweep at a lakehouse (its SQL analytics endpoint), a warehouse or a mirrored database."}
    return None


# =================================================================== SW3 ==============================================
# Round SW3 (Krusgraph Sweep): the workspace pass and C1. Read-only, REST reads only (no SQL statement), per workspace,
# with the signed-in user's own sign-in; the SW1 design, section 3.2, rules R2, R3 and R7, and P-23's tips C1, C2, C3
# and C7 (docs/DOMAINS-DESIGN.md section 8). Fixed rules, no AI, the same answer twice on the same reads.
#
#   R3  a schedule that runs for nothing downstream: an enabled schedule (Job Scheduler, D2) with runs in the window
#       (D3) whose item writes only to lakehouses Krusgraph can name (a notebook's default lakehouse; a pipeline's
#       notebook activities) and where nothing else in the workspace names those lakehouses in its definition, or only
#       R2 candidates do (D6). Its second branch, C1 (fewer than 1 run in 4 found new source data), needs the
#       krusgraph.health table and is read with source= (c1 below).
#   R2  a semantic model that is refreshed (D5) but is named in an unused-objects list (I-47, kind "model"; class B) or
#       has no report in the workspace bound to it and no data agent naming it (class C, an indication).
#   R7  items named like a test or a copy (test, tmp, copy, _old, (1)) with no enabled schedule and nothing seen
#       downstream; by name only (the design's "two items with the same definition" is not checked).
#   C2  runs that fill the interval: the median run above 80 % of the schedule's interval.
#   C3  failed runs and refreshes in the window, with those whose error reads as a capacity limit counted apart.
#   C7  hours of the day (UTC) when nothing Krusgraph can see ran, on every day of at least 14 days.
#
# Sources (read as documentation): microsoft/fabric-rest-api-specs platform/swagger.json (List Item Schedules, List
# Item Job Instances: Item.Read.All; "Most items have a limit of 100 recently completed entities"), as cited in
# pipeline_jobs.py and run_results.py; the job types RunNotebook and Pipeline (workload_api.RUN_JOB_TYPE, from Learn's
# notebook-public-api and pipeline-rest-api-capabilities); Power BI REST, Datasets - Get Refresh History In Group and
# Get Refresh Schedule In Group (Dataset.Read.All); getDefinition of notebooks, pipelines, semantic models (TMDL),
# reports (definition.pbir, as verify_build.report_shape reads it), APIs for GraphQL and data agents, as lineage reads them.

RUNNABLE = {"DataPipeline": "Pipeline", "Notebook": "RunNotebook"}        # item type -> the Job Scheduler's job type
ROUTES = {"DataPipeline": "dataPipelines", "Notebook": "notebooks", "SemanticModel": "semanticModels",
          "Report": "reports", "DataAgent": "dataAgents", "GraphQLApi": "items",
          "Eventstream": "items", "KQLQueryset": "items", "KQLDashboard": "items"}      # SW4: R4's readers
CONSUMERS = ("SemanticModel", "GraphQLApi", "DataAgent", "Notebook")        # whose definition can name a lakehouse
QUIET_ACTIVITIES = {"TridentNotebook", "Wait", "SetVariable", "AppendVariable", "Fail"}   # write nothing themselves
MAX_RUNNABLE = 40              # pipelines and notebooks whose schedules and runs are read
MAX_MODELS = 30                # semantic models whose refresh schedule and history are read
MAX_DEFINITIONS = 60           # getDefinition reads in one pass
MAX_LIST_LAKEHOUSES = 5        # lakehouses whose Files/krusgraph/unused/ is read
RUN_LIMIT = 100                # Fabric keeps about the 100 most recent job instances per item
REFRESH_TOP = 100
C_DAYS = 14                    # P-23: C1 and C7 need 14 days
C1_SHARE, C1_MIN_RUNS = 0.25, 4
C2_SHARE, C2_MIN_RUNS = 0.8, 3
CAPACITY = "capacity_paused_or_throttled"   # run_results.CATALOG's category for a capacity limit
NAME_PATTERNS = (("test", re.compile(r"(?<![a-z])test(?![a-z])", re.I)),
                 ("tmp", re.compile(r"(?<![a-z])tmp(?![a-z])", re.I)),
                 ("copy", re.compile(r"(?<![a-z])copy(?![a-z])", re.I)),
                 ("_old", re.compile(r"_old(?![a-z])", re.I)),
                 ("(1)", re.compile(r"\(\d+\)\s*$")))
_LAKEHOUSE_ID = re.compile(r'"default_lakehouse"\s*:\s*"([0-9a-fA-F-]{36})"')
_MODEL_ID = re.compile(r"semanticmodelid=([0-9a-fA-F-]{36})", re.I)
_FAILED = object()

NO_ACTION = ("cost_sweep changes nothing. Where the operator has switched on sweep_apply (SW5), it switches the schedule "
             "off with the switch_off id of this finding, after a dry run and a yes per item, and switch_on puts it back.")

WORKSPACE_CANNOT_SEE = (
    "Capacity units: run and refresh minutes are time, not CU. The CU per item is only in the Capacity Metrics app.",
    "Who opens reports, and reports, Excel workbooks or apps in other workspaces that use a model here (that needs the "
    "Fabric administrator's activity log, which Krusgraph does not read).",
    "System load on a SQL endpoint (\"Run by System\"): Query Insights stores only statements run in a user's context.",
    "Shortcuts from other lakehouses or workspaces, and readers outside this workspace.",
    "Schedules and runs of other item types (Spark job definitions, dataflows, copy jobs, lakehouse maintenance, "
    "materialized lake views, eventstreams): not read by this version.",
    "Runs older than about the 100 most recent per item (Fabric keeps no more) and refreshes beyond the 100 most recent.",
    "Whether anyone needs the freshness a schedule gives.",
)


def _t(v) -> datetime | None:
    """A Fabric or Power BI time (ISO 8601, Z or offset, any fraction) as naive UTC."""
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return (v.astimezone(timezone.utc).replace(tzinfo=None) if v.tzinfo else v).replace(microsecond=0)
    s = str(v).strip().replace(" ", "T")
    head, offset = s, ""
    m = re.match(r"^(.*?)(Z|[+-]\d\d:?\d\d)?$", s)
    if m:
        head, offset = m.group(1), m.group(2) or ""
    head = head.split(".")[0]
    try:
        t = datetime.fromisoformat(head)
    except ValueError:
        return None
    if offset and offset != "Z":
        sign = 1 if offset[0] == "+" else -1
        hh, mm = int(offset[1:3]), int(offset[-2:])
        t -= sign * timedelta(hours=hh, minutes=mm)
    return t


def _minutes(a: datetime | None, b: datetime | None) -> float | None:
    return round((b - a).total_seconds() / 60.0, 1) if a and b and b >= a else None


def _median(xs: list[float]) -> float | None:
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return round(xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2, 1)


def _per_30(minutes: float, days: int) -> float:
    return round(minutes * 30.0 / days, 1) if days else 0.0


def interval_minutes(schedule: dict) -> int | None:
    """Minutes between runs of one Job Scheduler schedule (Cron: interval; Daily: times; Weekly: weekdays x times)."""
    c = schedule.get("configuration") or {}
    kind = str(c.get("type") or "")
    times = len(c.get("times") or []) or None
    if kind == "Cron" and c.get("interval"):
        return int(c["interval"])
    if kind == "Daily" and times:
        return 1440 // times
    if kind == "Weekly" and times and c.get("weekdays"):
        return 10080 // (times * len(c["weekdays"]))
    return None


def refresh_interval(rs: dict) -> int | None:
    """Minutes between scheduled refreshes of a Power BI refresh schedule (days x times a week)."""
    days, times = len(rs.get("days") or []), len(rs.get("times") or [])
    return 10080 // (days * times) if rs.get("enabled") and days and times else None


def _schedule(s: dict) -> dict:
    c = s.get("configuration") or {}
    return {"id": s.get("id"), "enabled": bool(s.get("enabled")), "type": c.get("type"),
            "interval_minutes": interval_minutes(s), "times": c.get("times"), "weekdays": c.get("weekdays"),
            "time_zone": c.get("localTimeZoneId")}


def run_facts(instances: list[dict], start: datetime, end: datetime) -> dict:
    """The job instances of one item in the window: counts, minutes, failures, and whether Fabric's limit cut them."""
    starts = [_t(i.get("startTimeUtc")) for i in instances]
    inside = [(i, s) for i, s in zip(instances, starts) if s and start <= s < end]
    spans = [(i, s, _minutes(s, _t(i.get("endTimeUtc")))) for i, s in inside]
    durations = [d for _, _, d in spans if d is not None]
    done = [d for i, _, d in spans if i.get("status") == "Completed" and d is not None]
    oldest = min((s for s in starts if s), default=None)
    return {"runs": len(inside), "scheduled": sum(1 for i, _ in inside if i.get("invokeType") == "Scheduled"),
            "failed": sum(1 for i, _ in inside if i.get("status") == "Failed"),
            "run_minutes": round(sum(durations), 1), "median_minutes": _median(done), "completed": len(done),
            "first": _iso(min((s for _, s in inside), default=None)), "last": _iso(max((s for _, s in inside), default=None)),
            "cut": len(instances) >= RUN_LIMIT and oldest is not None and oldest > start,
            "_spans": [(s, _t(i.get("endTimeUtc"))) for i, s in inside],
            "_failures": [(s, i.get("failureReason") or {}) for i, s in inside if i.get("status") == "Failed"]}


def refresh_facts(refreshes: list[dict], start: datetime, end: datetime) -> dict:
    """The refresh history of one model in the window, in run_facts' shape, with the refresh types counted."""
    as_runs = [{"startTimeUtc": r.get("startTime"), "endTimeUtc": r.get("endTime"),
                "status": {"Completed": "Completed", "Failed": "Failed"}.get(r.get("status"), r.get("status")),
                "invokeType": "Scheduled" if r.get("refreshType") == "Scheduled" else r.get("refreshType"),
                "failureReason": {"message": str(r.get("serviceExceptionJson") or "")[:300]} if r.get("status") == "Failed" else None}
               for r in refreshes]
    out = run_facts(as_runs, start, end)
    starts = [t for r in refreshes if (t := _t(r.get("startTime")))]
    out["cut"] = len(refreshes) >= REFRESH_TOP and bool(starts) and min(starts) > start
    kinds: dict[str, int] = defaultdict(int)
    for r in refreshes:
        s = _t(r.get("startTime"))
        if s and start <= s < end:
            kinds[str(r.get("refreshType") or "unknown")] += 1
    out["by_type"] = dict(sorted(kinds.items()))
    return out


def _public(facts: dict) -> dict:
    return {k: v for k, v in facts.items() if not k.startswith("_")}


def name_marks(name: str) -> list[str]:
    """The fixed patterns of R7 the name matches."""
    return [label for label, rx in NAME_PATTERNS if rx.search(name or "")]


def report_model(parts: dict[str, str], by_name: dict[str, str]) -> str | None:
    """The id of the semantic model a report is bound to: definition.pbir's byConnection semanticmodelid, or its
    byPath "../<name>.SemanticModel" matched to a model in the workspace by name."""
    for path, text in parts.items():
        if not path.endswith("definition.pbir"):
            continue
        m = _MODEL_ID.search(text or "")
        if m:
            return m.group(1).lower()
        p = re.search(r'"path"\s*:\s*"\.\./([^"]+)\.SemanticModel"', text or "")
        if p:
            return by_name.get(p.group(1).lower())
    return None


def _text(parts) -> str:
    return "\n".join(str(v) for v in (parts or {}).values()).lower()


class _Pass:
    """One workspace pass: the reads (each counted, each failure kept), then the rules."""

    def __init__(self, reader, days: int, now: datetime | None):
        self.reader = reader
        self.start, self.end, self.days = window(days, now)
        self.reads: dict[str, int] = defaultdict(int)
        self.not_read: list[dict] = []
        self.defs: dict[str, dict | None] = {}
        self.cut: list[str] = []

    def read(self, what: str, item: dict, fn):
        self.reads[what] += 1
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - one unreadable item must not hide the rest; it is said, and no rule holds on it
            from .errors import explain
            a = explain(e, f"the {what} of {item.get('displayName')!r}")
            self.not_read.append({"item": item.get("displayName"), "type": item.get("type"), "read": what,
                                  "reason": a.get("kind", "unexpected"), "error": a.get("error", "")})
            return _FAILED

    def definition(self, item: dict) -> dict | None:
        """{path: text}, or None when it was not read (refused, or beyond MAX_DEFINITIONS)."""
        if item["id"] in self.defs:
            return self.defs[item["id"]]
        if self.reads["definition"] >= MAX_DEFINITIONS:
            self.defs[item["id"]] = None
            self.not_read.append({"item": item.get("displayName"), "type": item.get("type"), "read": "definition",
                                  "reason": "limit", "error": f"more than {MAX_DEFINITIONS} definitions in one pass"})
            return None
        got = self.read("definition", item, lambda: self.reader.definition(item))
        self.defs[item["id"]] = None if got is _FAILED else (got or {})
        return self.defs[item["id"]]


def _names_it(text: str, ids: set[str], name: str | None) -> bool:
    """Whether a definition's text (lower case) names a lakehouse: by one of its ids, or by its name as a whole word."""
    if any(i and i in text for i in ids):
        return True
    n = str(name or "").lower()
    return bool(n) and re.search(r"(?<![a-z0-9_])" + re.escape(n) + r"(?![a-z0-9_])", text) is not None


def _lakehouse_of(parts: dict | None) -> str | None:
    m = _LAKEHOUSE_ID.search(_text(parts)) if parts else None
    return m.group(1).lower() if m else None


def workspace_sweep(reader, workspace: str, days: int = MAX_DAYS, now: datetime | None = None) -> dict:
    """The workspace pass (SW3, with SW4's ranked answer; see the section comments). `reader` has items(),
    schedules(item), runs(item), refresh_schedule(model), refreshes(model), definition(item) and unused(lakehouse) ->
    unused_objects.Found | None; for SW4 also sql(item) -> an `execute` for a lakehouse's or warehouse's SQL endpoint
    (with close()) and kql_databases() -> the workspace's KQL databases; a reader without them is said, and R1, C1 and
    R4 are then not checked. The server passes Fabric's and Power BI's REST reads, the tests a fake."""
    from . import run_results as _rr
    from .lineage import as_json
    ps = _Pass(reader, days, now)
    items = sorted(({**i, "id": str(i.get("id") or "").lower()} for i in reader.items()),
                   key=lambda i: (str(i.get("type")), str(i.get("displayName")).lower(), i["id"]))
    ps.reads["items"] += 1
    by_id = {i["id"]: i for i in items}
    of_type: dict[str, list[dict]] = defaultdict(list)
    for i in items:
        of_type[str(i.get("type"))].append(i)

    # --- schedules and runs of pipelines and notebooks; refresh schedules and history of semantic models -------------
    runnable = [i for i in items if i.get("type") in RUNNABLE]
    if len(runnable) > MAX_RUNNABLE:
        ps.cut.append(f"The schedules and runs of {len(runnable) - MAX_RUNNABLE} of {len(runnable)} pipelines and notebooks "
                      f"(the first {MAX_RUNNABLE} by type and name were read).")
        runnable = runnable[:MAX_RUNNABLE]
    jobs: dict[str, dict] = {}
    for it in runnable:
        sch = ps.read("schedules", it, lambda: reader.schedules(it))
        runs = ps.read("runs", it, lambda: reader.runs(it))
        jobs[it["id"]] = {"schedules": None if sch is _FAILED else [_schedule(s) for s in sch or []],
                          "facts": None if runs is _FAILED else run_facts(runs or [], ps.start, ps.end)}
    models = of_type.get("SemanticModel", [])
    if len(models) > MAX_MODELS:
        ps.cut.append(f"The refreshes of {len(models) - MAX_MODELS} of {len(models)} semantic models (the first "
                      f"{MAX_MODELS} by name were read).")
        models = models[:MAX_MODELS]
    refresh: dict[str, dict] = {}
    for m in models:
        rs = ps.read("refresh_schedule", m, lambda: reader.refresh_schedule(m))
        rh = ps.read("refreshes", m, lambda: reader.refreshes(m))
        refresh[m["id"]] = {"schedule": None if rs is _FAILED else (rs or {}),
                            "facts": None if rh is _FAILED else refresh_facts(rh or [], ps.start, ps.end)}

    # --- R2: models refreshed for nothing Krusgraph can see -----------------------------------------------------------
    refreshed = [m for m in models if (refresh[m["id"]]["facts"] or {}).get("runs")]
    listed: dict[str, list[dict]] = defaultdict(list)
    bound: dict[str, list[str]] = defaultdict(list)
    named_by_agent: dict[str, list[str]] = defaultdict(list)
    bindings_complete = True
    lists_read: list[dict] = []
    if refreshed:
        for lh in of_type.get("Lakehouse", [])[:MAX_LIST_LAKEHOUSES]:
            found = ps.read("unused_list", lh, lambda: reader.unused(lh))
            if found is _FAILED or found is None:
                continue
            report = found.report()
            if report.get("files") or report.get("not_read") or report.get("skipped"):
                lists_read.append({"lakehouse": lh.get("displayName"), **report})
            for e in found.entries:
                if e.kind == "model":
                    listed[e.table.lower()].append({"lakehouse": lh.get("displayName"), **e.source(),
                                                    "reason": e.reason or "named as unused in the list"})
        if len(of_type.get("Lakehouse", [])) > MAX_LIST_LAKEHOUSES:
            ps.cut.append(f"Unused-objects lists in lakehouses beyond the first {MAX_LIST_LAKEHOUSES}.")
        by_name = {m.get("displayName", "").lower(): m["id"] for m in of_type.get("SemanticModel", [])}
        for rp in of_type.get("Report", []):
            parts = ps.definition(rp)
            target = report_model(parts, by_name) if parts is not None else None
            if parts is None or target is None:
                bindings_complete = bindings_complete and parts is not None and target is not None
                continue
            bound[target].append(rp.get("displayName"))
        for ag in of_type.get("DataAgent", []):
            parts = ps.definition(ag)
            if parts is None:
                bindings_complete = False
                continue
            text = _text(parts)
            for m in refreshed:
                if m["id"] in text:
                    named_by_agent[m["id"]].append(ag.get("displayName"))
    r2: dict[str, dict] = {}
    for m in refreshed:
        facts, rs = refresh[m["id"]]["facts"], refresh[m["id"]]["schedule"]
        in_list = listed.get(str(m.get("displayName")).lower())
        unseen = bindings_complete and not bound.get(m["id"]) and not named_by_agent.get(m["id"])
        if not in_list and not unseen:
            continue
        sched = None if rs is None else {"enabled": bool(rs.get("enabled")), "days": rs.get("days"), "times": rs.get("times"),
                                         "time_zone": rs.get("localTimeZoneId"), "interval_minutes": refresh_interval(rs)}
        if sched and sched["enabled"]:
            step = ("Switch off the model's scheduled refresh (the model's settings, Scheduled refresh) once whoever owns it "
                    "agrees nothing needs it. " + NO_ACTION)
        else:
            how = ", ".join(f"{k} {v}" for k, v in facts["by_type"].items())
            step = (f"It has no refresh schedule of its own and was refreshed by: {how}. Find the pipeline or app that "
                    "refreshes it and stop that step, once whoever owns it agrees nothing needs it. Krusgraph changes nothing.")
        r2[m["id"]] = {
            "rule": "R2", "title": "Semantic model refreshed with no use Krusgraph can see",
            "class": "B" if in_list else "C", "basis": "counted" if in_list else "indication",
            "item": {"name": m.get("displayName"), "type": "SemanticModel", "id": m["id"]},
            "condition": ("Refreshed in the window and named as unused (kind model) in an unused-objects list."
                          if in_list else "Refreshed in the window; no report in this workspace is bound to it and no "
                                          "data agent names it."),
            "evidence": {"refreshes": _public(facts), "refresh_schedule": sched,
                         "unused_from": in_list or "no use Krusgraph can see: no report in this workspace, no data agent",
                         "reports_bound": sorted(bound.get(m["id"], [])), "source": "Power BI refresh history; definitions"},
            "frees": {"refresh_minutes": facts["run_minutes"], "refresh_minutes_per_30_days": _per_30(facts["run_minutes"], ps.days),
                      "level": "load measured (refresh time, not CU)", "money": NO_MONEY},
            "next_step": step,
            **({"switch_off": [f"{m['id']}/refresh"]} if sched and sched["enabled"] else {}),     # SW5: sweep_apply's ids
            "cannot_see": ["Who opens the reports on it; reports, Excel or apps in other workspaces." if not in_list else
                           "Whether the list is still right: it says what the tool that wrote it saw.",
                           "Capacity units for these refreshes."],
        }

    # --- R3: schedules that run for nothing downstream ---------------------------------------------------------------
    endpoints = {str(i.get("displayName")).lower(): i["id"] for i in of_type.get("SQLEndpoint", [])}
    r3, r3_unknown = [], []
    candidates = [i for i in runnable if jobs[i["id"]]["schedules"] and any(s["enabled"] for s in jobs[i["id"]]["schedules"])
                  and (jobs[i["id"]]["facts"] or {}).get("runs")]
    consumers_read: dict[str, dict | None] | None = None
    for it in candidates:
        chain, targets, unknown = {it["id"]}, set(), None
        parts = ps.definition(it)
        if parts is None:
            unknown = "its definition could not be read"
        elif it["type"] == "Notebook":
            targets = {x for x in [_lakehouse_of(parts)] if x}
            unknown = None if targets else "the notebook has no default lakehouse Krusgraph can read"
        else:
            content = next((as_json(v) for k, v in parts.items() if k.endswith("pipeline-content.json")), {})
            acts = _rr.activities(content)
            other = sorted({a["type"] for a in acts if a["type"] not in QUIET_ACTIVITIES})
            if other or not acts:
                unknown = ("activities that write where Krusgraph does not read: " + ", ".join(map(str, other))) if other \
                    else "the pipeline has no activities Krusgraph can read"
            for a in acts:
                nb = by_id.get(str(a.get("notebook_id") or "").lower())
                if a["type"] == "TridentNotebook":
                    if nb is None:
                        unknown = unknown or "a notebook activity names a notebook outside this workspace"
                        continue
                    chain.add(nb["id"])
                    lh = _lakehouse_of(ps.definition(nb))
                    if lh:
                        targets.add(lh)
                    else:
                        unknown = unknown or f"the notebook {nb.get('displayName')} has no default lakehouse Krusgraph can read"
        if unknown or not targets:
            r3_unknown.append({"item": it.get("displayName"), "type": it.get("type"), "why": unknown or "no target"})
            continue
        if consumers_read is None:                 # read once, the first time a schedule's targets are known
            consumers_read = {c["id"]: ps.definition(c) for t in CONSUMERS for c in of_type.get(t, [])}
        downstream, blind = [], []
        for tid in sorted(targets):
            lh = by_id.get(tid) or {}
            ids = {tid, endpoints.get(str(lh.get("displayName")).lower(), "")}
            for cid, cparts in consumers_read.items():
                if cid in chain:
                    continue
                if cparts is None:
                    blind.append(by_id[cid].get("displayName"))
                    continue
                if _names_it(_text(cparts), ids, lh.get("displayName")):
                    downstream.append(cid)
        if blind:
            r3_unknown.append({"item": it.get("displayName"), "type": it.get("type"),
                               "why": "definitions not read: " + ", ".join(sorted(set(map(str, blind))))})
            continue
        in_use = [d for d in sorted(set(downstream)) if d not in r2]
        if in_use:
            continue
        facts = jobs[it["id"]]["facts"]
        on = [s for s in jobs[it["id"]]["schedules"] if s["enabled"]]
        r3.append({
            "rule": "R3", "title": "Schedule that runs for nothing downstream", "class": "B", "basis": "indication",
            "item": {"name": it.get("displayName"), "type": it.get("type"), "id": it["id"]},
            "condition": ("An enabled schedule with runs in the window; what it writes (" + ", ".join(
                str((by_id.get(t) or {}).get("displayName") or t) for t in sorted(targets)) + ") is named by nothing "
                "else in this workspace" + (", or only by models refreshed for no use Krusgraph can see (R2)" if downstream else "") + "."),
            "evidence": {"schedules": on, "runs": _public(facts),
                         "writes_to": sorted(str((by_id.get(t) or {}).get("displayName") or t) for t in targets),
                         "downstream": [{"name": by_id[d].get("displayName"), "type": by_id[d].get("type"), "rule": "R2"}
                                        for d in sorted(set(downstream))] or "nothing in this workspace",
                         "source": "Job Scheduler schedules and job instances; definitions"},
            "frees": {"run_minutes": facts["run_minutes"], "run_minutes_per_30_days": _per_30(facts["run_minutes"], ps.days),
                      "runs": facts["runs"], "level": "load measured (run time, not CU)", "money": NO_MONEY},
            "next_step": ("Check with the item's owner that nothing needs what it writes, then switch the schedule off in the "
                          "item's Schedule pane (schedule id " + ", ".join(str(s["id"]) for s in on) + "). " + NO_ACTION),
            "switch_off": [f"{it['id']}/{str(s['id']).lower()}" for s in on],                  # SW5: sweep_apply's ids
            "cannot_see": ["SQL readers of what it writes (Query Insights; cost_sweep with source= reads them).",
                           "Shortcuts and readers outside this workspace.", "Whether someone needs the freshness."],
        })

    # --- SW4: R1 (and C1) over the workspace's SQL sources, R1's lineage condition, R4 --------------------------------
    sql = _sql_pass(ps, reader, items)
    r1 = _r1_lineage(ps, sql["r1"], of_type, endpoints)
    r4, r4_why = _r4(ps, reader, of_type)

    # --- R7: names like a test or a copy -------------------------------------------------------------------------------
    stores = {str(i.get("displayName")).lower() for t in ("Lakehouse", "Warehouse") for i in of_type.get(t, [])}
    r7_items = []
    for it in items:
        if it.get("type") == "SQLEndpoint" or (it.get("type") == "SemanticModel" and str(it.get("displayName")).lower() in stores):
            continue                                   # made by Fabric with its lakehouse or warehouse
        marks = name_marks(str(it.get("displayName")))
        if not marks:
            continue
        schedule, downstream = "not read for this item type", "not checked for this item type"
        if it["id"] in jobs:
            sch = jobs[it["id"]]["schedules"]
            if sch and any(s["enabled"] for s in sch):
                continue
            schedule = "not read" if sch is None else "none enabled"
        elif it["id"] in refresh:
            rs = refresh[it["id"]]["schedule"]
            if rs and rs.get("enabled"):
                continue
            schedule, downstream = ("not read" if rs is None else "no scheduled refresh"), "not checked"
            if refreshed and bindings_complete:
                if bound.get(it["id"]) or named_by_agent.get(it["id"]):
                    continue
                downstream = "no report in this workspace, no data agent"
        elif it.get("type") == "Lakehouse" and consumers_read is not None:
            ids = {it["id"], endpoints.get(str(it.get("displayName")).lower(), "")}
            hit = [c for c, p in consumers_read.items() if p is not None and _names_it(_text(p), ids, it.get("displayName"))]
            if hit:
                continue
            downstream = "nothing in this workspace names it" if all(p is not None for p in consumers_read.values()) \
                else "not all definitions read"
        r7_items.append({"name": it.get("displayName"), "type": it.get("type"), "id": it["id"], "matches": marks,
                         "schedule": schedule, "downstream": downstream})
    same, compared = _same_definitions(ps, of_type, jobs, refresh)
    r7 = None
    if r7_items or same:
        r7 = {"rule": "R7", "title": "Items named like a test or a copy, or with the same definition", "class": "D",
              "basis": "indication",
              "condition": "The name matches a fixed pattern (" + ", ".join(label for label, _ in NAME_PATTERNS) + ") and the "
                           "item has no enabled schedule Krusgraph can see; or two items of the same type have the same "
                           "definition and at least one of them has no enabled schedule.",
              "items": r7_items,
              "same_definition": same,
              "evidence": {"source": "the workspace's item list; schedules; definitions where read",
                           "compared": compared},
              "frees": {"level": "order and storage; capacity only when an item has a schedule (R3) or wakes an endpoint (R1)",
                        "money": NO_MONEY},
              "next_step": "For each, ask its owner whether it is still needed; removing it is theirs to do. Krusgraph never "
                           "deletes an item it did not build.",
              "cannot_see": ["Whether the name tells the truth.", "When the item was created and how much it stores."]}

    # --- C2, C3, C7: tips from the runs ----------------------------------------------------------------------------------
    tips = []
    filling, failed = [], []
    for it in runnable:
        j = jobs[it["id"]]
        f = j["facts"]
        on = [s for s in j["schedules"] or [] if s["enabled"] and s["interval_minutes"]]
        if f and on and f["completed"] >= C2_MIN_RUNS and f["median_minutes"] is not None:
            every = min(s["interval_minutes"] for s in on)
            if f["median_minutes"] > C2_SHARE * every:
                filling.append({"name": it.get("displayName"), "type": it.get("type"), "median_minutes": f["median_minutes"],
                                "interval_minutes": every, "completed_runs": f["completed"]})
        if f and f["failed"]:
            failed.append((it, f))
    for m in models:
        f, rs = refresh[m["id"]]["facts"], refresh[m["id"]]["schedule"]
        every = refresh_interval(rs or {})
        if f and every and f["completed"] >= C2_MIN_RUNS and f["median_minutes"] is not None and f["median_minutes"] > C2_SHARE * every:
            filling.append({"name": m.get("displayName"), "type": "SemanticModel", "median_minutes": f["median_minutes"],
                            "interval_minutes": every, "completed_runs": f["completed"]})
        if f and f["failed"]:
            failed.append((m, f))
    if filling:
        tips.append({"rule": "C2", "title": "Runs that fill the interval", "basis": "counted",
                     "condition": f"The median completed run is longer than {int(C2_SHARE * 100)}% of the schedule's interval "
                                  f"(at least {C2_MIN_RUNS} completed runs in the window).",
                     "items": sorted(filling, key=lambda x: (str(x["name"]).lower(), x["type"])),
                     "says": "Runs can overlap or queue behind each other.",
                     "cannot_see": ["Why the runs are slow."]})
    if failed:
        rows = []
        for it, f in sorted(failed, key=lambda x: str(x[0].get("displayName")).lower()):
            cap = [s for s, why in f["_failures"]
                   if _rr.classify(str(why.get("message") or ""), why.get("errorCode")).get("category") == CAPACITY]
            rows.append({"name": it.get("displayName"), "type": it.get("type"), "failed": f["failed"], "of": f["runs"],
                         "capacity_limit": len(cap),
                         "hours_utc": sorted({s.hour for s, _ in f["_failures"]})})
        tips.append({"rule": "C3", "title": "Failed and capacity-limited runs", "basis": "counted",
                     "condition": "Any failed run or refresh in the window.", "items": rows,
                     "says": (f"{sum(r['failed'] for r in rows)} failed run(s) or refresh(es) in {ps.days} days, "
                              f"{sum(r['capacity_limit'] for r in rows)} with an error that reads as a capacity limit."),
                     "classified": _rr.HEURISTIC,
                     "cannot_see": ["What else ran on the capacity then: that is in the Capacity Metrics app."]})
    c7, c7_why = _c7(ps, runnable, jobs, models, refresh)
    if c7:
        tips.append(c7)
    r5, r5_why = _r5(ps, runnable, jobs, models, refresh, sql, c7_why)
    r6 = _r6(of_type)

    # --- the answer ------------------------------------------------------------------------------------------------------
    findings = rank(r1 + sql["c1"] + list(r2.values()) + r3 + r4 + ([r5] if r5 else []) + ([r7] if r7 else [])
                    + ([r6] if r6 else []), ps.days)
    not_checked = list(sql["not_checked"])
    for f in r1:
        if not f["lineage"]["checked"]:
            not_checked.append({"rule": "R1", "why": f"{f['item']['name']}: {f['lineage']['why']}"})
    if r4_why:
        not_checked.append({"rule": "R4", "why": r4_why})
    if r5_why:
        not_checked.append({"rule": "R5", "why": r5_why})
    if r3_unknown:
        not_checked.append({"rule": "R3", "why": "what these scheduled items write, or what reads it, is not known",
                            "items": r3_unknown})
    if refreshed and not bindings_complete:
        not_checked.append({"rule": "R2", "why": "not every report's or data agent's definition was read, so a model "
                                                 "without a list is not called unused"})
    if c7_why:
        not_checked.append({"rule": "C7", "why": c7_why})
    cannot = list(WORKSPACE_CANNOT_SEE) + ps.cut + sql["cut"]
    woken = [e["name"] for e in sql["endpoints"]]
    out = {
        "workspace": {"name": workspace, "items": len(items)},
        "window": {"from": _ts(ps.start) + "Z", "to": _ts(ps.end) + "Z", "days": ps.days},
        "read": {"rest_reads": dict(sorted(ps.reads.items())), "statements_run": sql["statements_run"],
                 "endpoints_queried": woken,
                 "note": (f"REST reads as you, and {sql['statements_run']} SQL statement(s) on {len(woken)} endpoint(s) "
                          "(Query Insights, and the health table where there is one). The statements are billable, wake "
                          "an idle endpoint and show in Query Insights within about 15 minutes."
                          if sql["statements_run"] else
                          "REST reads only, as you: no SQL statement was run and no endpoint was woken.")},
        "covered": {"items": len(items), "pipelines_and_notebooks": len(runnable), "semantic_models": len(models),
                    "sql_endpoints": sql["covered"], "eventhouses": len(of_type.get("Eventhouse", [])),
                    "definitions_read": sum(1 for v in ps.defs.values() if v is not None)},
        "ranking": RANKING,
        "summary": {"pipelines_and_notebooks": len(runnable),
                    "with_enabled_schedule": sum(1 for i in runnable if any(s["enabled"] for s in jobs[i["id"]]["schedules"] or [])),
                    "runs": sum((jobs[i["id"]]["facts"] or {}).get("runs", 0) for i in runnable),
                    "run_minutes": round(sum((jobs[i["id"]]["facts"] or {}).get("run_minutes", 0) for i in runnable), 1),
                    "semantic_models": len(models),
                    "refreshes": sum((refresh[m["id"]]["facts"] or {}).get("runs", 0) for m in models),
                    "refresh_minutes": round(sum((refresh[m["id"]]["facts"] or {}).get("run_minutes", 0) for m in models), 1)},
        "findings": findings,
        "sql": sql["endpoints"],
        "tips": tips,
        "not_checked": not_checked,
        "not_read": ps.not_read,
        "cannot_see": cannot,
        "money": NO_MONEY,
    }
    if lists_read:
        out["unused_lists"] = lists_read
    return out


def _c7(ps: _Pass, runnable, jobs, models, refresh) -> tuple[dict | None, str | None]:
    """C7: hours of the day (UTC) with no run or refresh on any day of the window, and weekends without one; or why not."""
    if ps.days < C_DAYS:
        return None, f"it needs {C_DAYS} days; the window has {ps.days}."
    facts = [(i, jobs[i["id"]]["facts"]) for i in runnable] + [(m, refresh[m["id"]]["facts"]) for m in models]
    blind = [str(i.get("displayName")) for i, f in facts if f is None]
    cut = [str(i.get("displayName")) for i, f in facts if f and f["cut"]]
    if blind or cut or ps.cut:
        parts = ([f"runs not read: {', '.join(blind)}"] if blind else []) + \
                ([f"runs beyond Fabric's last {RUN_LIMIT} not readable for: {', '.join(cut)}"] if cut else []) + \
                (["not every item was read"] if ps.cut else [])
        return None, "every run of the window must be read; " + "; ".join(parts) + "."
    busy, run_days = _busy(f for _, f in facts)
    idle = [h for h in range(24) if not busy[h]]
    weekend = _weekend_days(ps)
    quiet_weekend = bool(weekend) and not any(d in run_days for d in weekend)
    if not idle and not quiet_weekend:
        return None, None
    ranges = _hour_ranges(idle)
    words = []
    if len(idle) == 24:
        words.append(f"Nothing Krusgraph can see ran in this workspace in {ps.days} days.")
    elif idle:
        words.append(f"Nothing Krusgraph can see ran between {', '.join(ranges)} UTC on any of {ps.days} days.")
    if quiet_weekend and len(idle) < 24:
        words.append(f"Nothing ran on any of the {len(weekend)} weekend days.")
    return {"rule": "C7", "title": "Hours when nothing Krusgraph can see runs", "basis": "counted",
            "condition": f"No run or refresh in the same hours on every day of at least {C_DAYS} days (UTC).",
            "idle_hours_utc": ranges, "weekend_days_without_runs": len(weekend) if quiet_weekend else 0,
            "runs_by_hour_utc": busy, "says": " ".join(words),
            "use": "One input to a decision to pause the capacity at those hours, never the decision.",
            "cannot_see": ["Reports opened, Copilot, SQL queries (cost_sweep with source= reads them), other workspaces "
                           "on the capacity."]}, None


def _busy(facts) -> tuple[list[int], set]:
    """Runs (or refreshes) per hour of the day (UTC) over run_facts' spans, and the days with a run."""
    busy = [0] * 24
    run_days = set()
    for f in facts:
        for s, e in f["_spans"]:
            e = e if e and e >= s else s
            run_days.add(s.date())
            h = s.replace(minute=0, second=0)
            while h <= e and h < s + timedelta(hours=24):
                busy[h.hour] += 1
                h += timedelta(hours=1)
            if e - s >= timedelta(hours=24):
                busy = [b + 1 for b in busy]
    return busy, run_days


def _weekend_days(ps: _Pass) -> list[date]:
    """The whole Saturdays and Sundays inside the window."""
    first = ps.start.date() + timedelta(days=1) if ps.start.time() != datetime.min.time() else ps.start.date()
    whole = [first + timedelta(days=d) for d in range((ps.end.date() - first).days)]
    return [d for d in whole if d.weekday() >= 5]


def _hour_ranges(hours: list[int]) -> list[str]:
    """[19, 20, 21, 22, 23, 0, 1] -> ["19:00-02:00"]: runs of idle hours, joined over midnight."""
    if not hours:
        return []
    if len(hours) == 24:
        return ["00:00-24:00"]
    s = set(hours)
    starts = [h for h in hours if (h - 1) % 24 not in s]
    out = []
    for a in sorted(starts):
        b = a
        while (b + 1) % 24 in s:
            b = (b + 1) % 24
        out.append(f"{a:02d}:00-{(b + 1) % 24:02d}:00")
    return out


# ------------------------------------------------------------------ C1: on one lakehouse, from krusgraph.health ------

HEALTH_ROWS = 5000
HEALTH_EXISTS_SQL = ("SELECT TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE (TABLE_SCHEMA = 'krusgraph' AND "
                     "TABLE_NAME = 'health') OR (TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'krusgraph_health')")


def health_sql(name: str, start: datetime, end: datetime) -> str:
    """The freshness rows of the check notebook's health table (health.py) in the window: per run and source table, the
    minutes since the table's last write."""
    return (f"SELECT TOP ({HEALTH_ROWS}) plan_id, run_id, checked_at, [object], [count] FROM {name} "
            "WHERE [check] = 'freshness' AND [rule] = 'minutes since last write' "
            f"AND checked_at >= '{_ts(start)}' AND checked_at < '{_ts(end)}' ORDER BY checked_at DESC")


def c1_plans(rows: list[dict]) -> list[dict]:
    """Per plan: the check runs in order and, for each run after the first, whether a source table was written after
    the run before it (minutes since last write shorter than the time between the two runs)."""
    plans: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in rows:
        r = {str(k).lower(): v for k, v in r.items()}
        run = plans[str(r.get("plan_id"))].setdefault(str(r.get("run_id")), {"at": None, "minutes": []})
        at = _t(r.get("checked_at"))
        run["at"] = max(x for x in (run["at"], at) if x) if (run["at"] or at) else None
        run["minutes"].append(None if r.get("count") is None else _num(r.get("count")))
    out = []
    for plan_id, runs in sorted(plans.items()):
        ordered = sorted((v for v in runs.values() if v["at"]), key=lambda v: v["at"])
        compared = new = unknown = 0
        for prev, cur in zip(ordered, ordered[1:]):
            gap = (cur["at"] - prev["at"]).total_seconds() / 60.0
            known = [m for m in cur["minutes"] if m is not None]
            if not known:
                unknown += 1
                continue
            compared += 1
            if any(m < gap for m in known):
                new += 1
        out.append({"plan_id": plan_id, "runs": len(ordered), "compared": compared, "found_new_data": new,
                    "without_history": unknown, "first": _iso(ordered[0]["at"]) if ordered else None,
                    "last": _iso(ordered[-1]["at"]) if ordered else None,
                    "sources": max((len(v["minutes"]) for v in ordered), default=0)})
    return out


def c1(execute, item: dict, days: int = MAX_DAYS, now: datetime | None = None) -> dict:
    """R3's second branch on one lakehouse: {statements_run, findings, plans, note}. Reads the health table only when
    it exists (one statement to ask, one to read). Raises what execute raises."""
    start, end, days = window(days, now)
    found = execute(HEALTH_EXISTS_SQL)
    if not found:
        return {"statements_run": 1, "findings": [], "plans": [],
                "note": "No krusgraph.health table in this lakehouse: C1 needs the check notebook of a pipeline Krusgraph made."}
    first = {str(k).lower(): v for k, v in found[0].items()}
    name = "[krusgraph].[health]" if str(first.get("table_schema")).lower() == "krusgraph" else "[dbo].[krusgraph_health]"
    plans = c1_plans(execute(health_sql(name, start, end)))
    findings = []
    for p in plans:
        if days < C_DAYS or p["compared"] < C1_MIN_RUNS or p["found_new_data"] >= C1_SHARE * p["compared"]:
            continue
        findings.append({
            "rule": "R3", "via": "C1", "title": "Schedule that runs more often than its data changes", "class": "B",
            "basis": "counted", "item": {"name": f"the pipeline whose check writes {p['plan_id']}", "type": "DataPipeline",
                                         "plan_id": p["plan_id"]},
            "condition": f"Fewer than 1 check run in {int(1 / C1_SHARE)} found a source table written since the run before it "
                         f"(at least {C1_MIN_RUNS} runs compared, {C_DAYS} days or more).",
            "evidence": {**p, "source": f"{name} (freshness rows)"},
            "says": (f"The pipeline's check ran {p['runs']} times in {days} days. The source tables had new data before "
                     f"{p['found_new_data']} of the {p['compared']} runs compared."),
            "frees": {"runs_without_new_data": p["compared"] - p["found_new_data"],
                      "level": "runs counted; their minutes are read by cost_sweep without source", "money": NO_MONEY},
            "next_step": "Run the pipeline less often (its Schedule pane), at about the rate its sources change. " + NO_ACTION,
            "cannot_see": ["Whether someone needs the freshness.",
                           "Writes the check does not see: it reads the Delta history of the source tables only."]})
    note = None if days >= C_DAYS else f"C1 needs {C_DAYS} days; the window has {days}."
    return {"statements_run": 2, "findings": findings, "plans": plans, "note": note}


# =================================================================== SW4 ==============================================
# Round SW4: one ranked answer over a workspace. cost_sweep without a source now also reads who queries each lakehouse
# and warehouse SQL endpoint in the workspace (R1, the SW2 read: two statements each, at most MAX_ENDPOINTS) and C1 from
# a lakehouse's health table, checks R1's last condition (nothing Krusgraph can see reads the endpoint over SQL), and
# adds the design's R4, R5, R6 and R7's second branch. Every finding has the same shape and is ranked by evidence class,
# then by measured load (the SW1 design, section 3.2). Read-only, per workspace, with the user's own sign-in, no admin
# role, no Azure permission, no money, no change, no delete. Fixed rules, no AI, the same answer twice on the same reads.
#
#   R1  as SW2, per endpoint, plus its lineage condition: no API for GraphQL, semantic model or data agent in the
#       workspace names the endpoint (by the lakehouse's or warehouse's id, the SQL endpoint's id or the name). When one
#       does, the load is still counted but may be that item's use: the finding drops to class B and names it. The
#       default semantic model of a lakehouse (same name) is not counted as a reader here; it is R6's.
#   R4  an eventhouse that nothing Krusgraph can see reads or writes: no eventstream, KQL queryset, KQL dashboard,
#       pipeline, notebook, semantic model or data agent in the workspace names it or one of its KQL databases. Class C,
#       an indication, the weakest rule: an eventhouse's own queries and ingestion are not read.
#   R5  a capacity on around the clock with low use, as far as this workspace shows: hours of the day (UTC) with no run,
#       no refresh and no SQL statement on any day of at least 14 days, at least R5_MIN_HOURS of them in a row, or no
#       activity on every weekend day; only when every run and every SQL endpoint of the workspace was read. Whether the
#       capacity is Active all the time is not read (that needs Capacity.Read.All or Azure Cost Management, which
#       Krusgraph does not ask for). Class C, an indication. Hours, never an amount.
#   R6  a semantic model with the name of a lakehouse or warehouse in the workspace (the default model Fabric made with
#       it): "check the endpoint's sync setting". Class D, "to check", lowest.
#   R7  (second branch) two items of the same type whose definitions are the same (every part but .platform, line ends
#       trimmed), at least one of them without an enabled schedule; compared among the definitions read.
#
# Sources: as SW2 and SW3; Fabric REST "List KQL Databases" (Workspace.Read.All; properties.parentEventhouseItemId),
# microsoft/fabric-rest-api-specs kqlDatabase/swagger.json; getDefinition by the generic items route
# (Items - Get Item Definition) for eventstreams, KQL querysets and KQL dashboards.

SQL_TYPES = ("Lakehouse", "Warehouse")          # the items whose SQL endpoint has Query Insights
MAX_ENDPOINTS = 5                               # SQL endpoints whose Query Insights one pass reads (2 statements each)
R1_READERS = ("SemanticModel", "GraphQLApi", "DataAgent")        # what reads an endpoint over SQL (the lineage tool's D6)
EVENTHOUSE_READERS = ("Eventstream", "KQLQueryset", "KQLDashboard", "DataPipeline", "Notebook", "SemanticModel", "DataAgent")
R7_COMPARE = ("Notebook", "DataPipeline", "Report")              # definitions read for R7 when the cap allows
RULE_ORDER = ("R1", "R3", "R2", "R4", "R5", "R7", "R6")         # within a class and the same load; R6 last (the design)
R5_MIN_HOURS = 4                                # a window worth a pause: at least this many idle hours in a row
CLASSES = {"A": "Load counted with no user: SQL statements around the clock that nothing in the workspace explains (R1).",
           "B": "Runs on a clock for nothing seen downstream, or counted load something in the workspace may explain: "
                "R3, C1, R2 named in an unused-objects list, R1 with a reader Krusgraph can name.",
           "C": "No use Krusgraph can see: R2 without a list, R4, R5. Indications.",
           "D": "Looks like a test or a copy, or a setting to check: R7, R6."}
RANKING = {"order": "By evidence class (A first), then by the load counted (minutes per 30 days: run or refresh time, or "
                    "the CPU time of SQL statements; time, not capacity units), then by rule and name.",
           "classes": CLASSES, "rule_order": list(RULE_ORDER), "same_answer": "Fixed rules, no AI: the same reads give the same answer."}


class _Counted:
    """An `execute` that counts the statements sent through it."""

    def __init__(self, execute):
        self.execute, self.n = execute, 0

    def __call__(self, sql):
        self.n += 1
        return self.execute(sql)

    def close(self):
        getattr(self.execute, "close", lambda: None)()


def _sql_pass(ps: _Pass, reader, items: list[dict]) -> dict:
    """R1 (Query Insights) and C1 (the health table) on the workspace's lakehouses and warehouses, at most MAX_ENDPOINTS:
    {endpoints, r1, c1, statements_run, covered, not_checked, cut}."""
    from .errors import explain
    out = {"endpoints": [], "r1": [], "c1": [], "statements_run": 0, "not_checked": [], "cut": [],
           "complete": True, "hours": [0] * 24, "days": set()}
    sources = [i for i in items if i.get("type") in SQL_TYPES]
    out["covered"] = {"found": len(sources), "read": 0}
    if not sources:
        return out
    if not hasattr(reader, "sql"):
        out["complete"] = False
        out["not_checked"].append({"rule": "R1", "why": "Query Insights was not read in this pass."})
        return out
    if len(sources) > MAX_ENDPOINTS:
        out["complete"] = False
        rest = ", ".join(str(i.get("displayName")) for i in sources[MAX_ENDPOINTS:])
        out["cut"].append(f"Who queries {len(sources) - MAX_ENDPOINTS} more SQL endpoint(s) ({rest}): the first "
                          f"{MAX_ENDPOINTS} by type and name were read; cost_sweep with source=<name> reads one of the others.")
        sources = sources[:MAX_ENDPOINTS]
    now = ps.end.replace(tzinfo=timezone.utc)
    for it in sources:
        got = ps.read("sql_connection", it, lambda: reader.sql(it))
        if got is _FAILED:
            out["complete"] = False
            continue
        ex = _Counted(got)
        try:
            try:
                qi = sweep(ex, it, ps.days, now)
            except Exception as e:  # noqa: BLE001 - one endpoint that refuses must not hide the rest; it is said
                refused = no_access(e)
                a = refused or explain(e, f"Query Insights of {it.get('displayName')!r}")
                ps.not_read.append({"item": it.get("displayName"), "type": it.get("type"), "read": "query_insights",
                                    "reason": a.get("kind", "unexpected"), "error": a.get("error", "")})
                out["complete"] = False
                continue
            row = {"name": it.get("displayName"), "type": it.get("type"), **qi["summary"]}
            for r in qi["readers"]:
                out["hours"] = [a + b for a, b in zip(out["hours"], r["statements_by_hour_utc"])]
                out["days"] |= {date.fromisoformat(d["day"]) for d in r["per_day"]}
            for f in qi["findings"]:
                out["r1"].append({**f, "item": {"name": it.get("displayName"), "type": it.get("type"), "id": it["id"]}})
            if it.get("type") == "Lakehouse":
                try:
                    got_c1 = c1(ex, it, ps.days, now)
                    out["c1"] += got_c1["findings"]
                    row["c1"] = {"plans": got_c1["plans"], **({"note": got_c1["note"]} if got_c1["note"] else {})}
                except Exception as e:  # noqa: BLE001 - C1 is one more rule; Query Insights was read
                    ps.not_read.append({"item": it.get("displayName"), "type": it.get("type"), "read": "health table",
                                        "reason": explain(e, "the health table").get("kind", "unexpected"), "error": ""})
            out["endpoints"].append({**row, "statements_run": ex.n})
            out["covered"]["read"] += 1
        finally:
            out["statements_run"] += ex.n
            ex.close()
    return out


def _r1_lineage(ps: _Pass, found: list[dict], of_type: dict, endpoints: dict) -> list[dict]:
    """R1's last condition: whether an API for GraphQL, a semantic model or a data agent in the workspace names the
    endpoint. Sets `lineage` on each finding; a finding something may explain drops to class B and names it."""
    stores = {str(i.get("displayName")).lower() for t in SQL_TYPES for i in of_type.get(t, [])}
    out = []
    for f in found:
        it = f["item"]
        ids = {it["id"], endpoints.get(str(it["name"]).lower(), "")}
        names, blind = [], []
        for t in R1_READERS:
            for c in of_type.get(t, []):
                if t == "SemanticModel" and str(c.get("displayName")).lower() in stores:
                    continue                            # the default model Fabric made with a lakehouse: R6's
                parts = ps.definition(c)
                if parts is None:
                    blind.append(str(c.get("displayName")))
                elif _names_it(_text(parts), ids, it["name"]):
                    names.append({"name": c.get("displayName"), "type": t, "id": c["id"]})
        f = {k: v for k, v in f.items() if k != "not_checked"}
        if names:
            f["class"] = "B"
            f["lineage"] = {"checked": True, "may_be_explained_by": names}
            f["next_step"] = ("These items in the workspace read the endpoint over SQL: " + ", ".join(
                f"{n['name']} ({n['type']})" for n in names) + ". Check whether one of them is the steady reader; if so, "
                "the question is whether anyone uses it. Otherwise: " + f["next_step"])
        elif blind:
            f["lineage"] = {"checked": False, "why": "definitions not read: " + ", ".join(sorted(set(blind)))}
        else:
            f["lineage"] = {"checked": True, "explained_by": "nothing in this workspace: no API for GraphQL, semantic "
                                                             "model or data agent names the endpoint"}
        out.append(f)
    return out


def _r4(ps: _Pass, reader, of_type: dict) -> tuple[list[dict], str | None]:
    """R4: eventhouses nothing in the workspace names; or why it was not checked."""
    houses = of_type.get("Eventhouse", [])
    if not houses:
        return [], None
    if not hasattr(reader, "kql_databases"):
        return [], "the workspace's KQL databases were not read in this pass."
    dbs = ps.read("kql_databases", {"displayName": "the workspace's KQL databases", "type": "KQLDatabase"},
                  lambda: reader.kql_databases())
    if dbs is _FAILED:
        return [], "which KQL databases belong to which eventhouse could not be read."
    readers = [c for t in EVENTHOUSE_READERS for c in of_type.get(t, [])]
    parts = {c["id"]: ps.definition(c) for c in readers}
    blind = sorted({str(c.get("displayName")) for c in readers if parts[c["id"]] is None})
    if blind:
        return [], "definitions not read: " + ", ".join(blind) + "."
    out = []
    for h in houses:
        mine = sorted((d for d in dbs or [] if str((d.get("properties") or {}).get("parentEventhouseItemId") or "").lower() == h["id"]),
                      key=lambda d: str(d.get("displayName")).lower())
        ids = {h["id"]} | {str(d.get("id") or "").lower() for d in mine}
        names = [h.get("displayName")] + [d.get("displayName") for d in mine]
        if any(p is not None and any(_names_it(_text(p), ids, n) for n in names) for p in parts.values()):
            continue
        out.append({
            "rule": "R4", "title": "Eventhouse that nothing Krusgraph can see reads or writes", "class": "C",
            "basis": "indication", "item": {"name": h.get("displayName"), "type": "Eventhouse", "id": h["id"]},
            "condition": ("No eventstream, KQL queryset, KQL dashboard, pipeline, notebook, semantic model or data agent "
                          "in this workspace names the eventhouse or its KQL databases."),
            "evidence": {"kql_databases": [d.get("displayName") for d in mine], "named_by": "nothing in this workspace",
                         "definitions_read": len(readers),
                         "check": "Always-On or a minimum capacity keeps an eventhouse running: check its settings.",
                         "source": "the workspace's item list; List KQL Databases; definitions"},
            "frees": {"level": "no figure: Krusgraph does not read an eventhouse's own consumption", "money": NO_MONEY},
            "next_step": ("Open the eventhouse's settings and check Always-On and the minimum capacity. If it is empty "
                          "and nobody needs it, removing it is its owner's to do. Krusgraph never deletes an item it did not build."),
            "cannot_see": ["Queries and ingestion (they need workspace monitoring or the eventhouse's own query log).",
                           "Readers that connect by the query URI only, and readers in other workspaces.",
                           "When the eventhouse was created and how much it stores."],
        })
    return out, None


def _digest(parts: dict) -> str:
    import hashlib
    import json
    norm = sorted((k, "\n".join(line.rstrip() for line in str(v).strip().splitlines()))
                  for k, v in parts.items() if not k.endswith(".platform"))
    return hashlib.sha256(json.dumps(norm).encode()).hexdigest()


def _same_definitions(ps: _Pass, of_type: dict, jobs: dict, refresh: dict) -> tuple[list[dict], dict]:
    """R7's second branch: groups of two or more items of one type with the same definition, at least one of them
    without an enabled schedule; and how many definitions were compared."""
    skipped = 0
    for t in R7_COMPARE:
        for it in of_type.get(t, []):
            if it["id"] in ps.defs:
                continue
            if ps.reads["definition"] >= MAX_DEFINITIONS:
                skipped += 1
                continue
            ps.definition(it)
    by_id = {i["id"]: i for v in of_type.values() for i in v}
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for iid, parts in ps.defs.items():
        if parts and iid in by_id:
            groups[(str(by_id[iid].get("type")), _digest(parts))].append(by_id[iid])

    def state(it: dict) -> str:
        if it["id"] in jobs:
            sch = jobs[it["id"]]["schedules"]
            return "not read" if sch is None else ("enabled" if any(s["enabled"] for s in sch) else "none enabled")
        if it["id"] in refresh:
            rs = refresh[it["id"]]["schedule"]
            return "not read" if rs is None else ("enabled" if rs.get("enabled") else "no scheduled refresh")
        return "not read for this item type"
    out = []
    for (t, _d), its in sorted(groups.items(), key=lambda kv: (kv[0][0], sorted(str(i.get("displayName")).lower() for i in kv[1]))):
        if len(its) < 2:
            continue
        rows = sorted(({"name": i.get("displayName"), "id": i["id"], "schedule": state(i)} for i in its),
                      key=lambda r: (str(r["name"]).lower(), r["id"]))
        if all(r["schedule"] == "enabled" for r in rows):
            continue
        out.append({"type": t, "items": rows})
    compared = {"definitions_compared": sum(1 for v in ps.defs.values() if v), "not_compared": skipped}
    return out, compared


def _r6(of_type: dict) -> dict | None:
    """R6: semantic models with the name of a lakehouse or warehouse in the workspace."""
    stores = {str(i.get("displayName")).lower(): i for t in SQL_TYPES for i in of_type.get(t, [])}
    found = [{"name": m.get("displayName"), "type": "SemanticModel", "id": m["id"],
              "of": {"name": stores[str(m.get("displayName")).lower()].get("displayName"),
                     "type": stores[str(m.get("displayName")).lower()].get("type")}}
             for m in of_type.get("SemanticModel", []) if str(m.get("displayName")).lower() in stores]
    if not found:
        return None
    return {"rule": "R6", "title": "Default semantic model of a SQL endpoint: check its sync setting", "class": "D",
            "basis": "to check",
            "condition": "A semantic model has the name of a lakehouse or warehouse in this workspace (the default model "
                         "Fabric made with it).",
            "items": found,
            "evidence": {"source": "the workspace's item list",
                         "says": ("Microsoft Learn says there is no automatic sync for semantic models any more and that "
                                  "default semantic models are being retired; a community report says an older endpoint "
                                  "used less capacity once its setting \"Sync the default Power BI semantic model\" was "
                                  "switched off.")},
            "frees": {"level": "no figure: Krusgraph cannot read the setting or its load", "money": NO_MONEY},
            "next_step": ("Open the SQL analytics endpoint's settings and see whether \"Sync the default Power BI semantic "
                          "model\" is there and on. Krusgraph changes nothing."),
            "cannot_see": ["The setting's value: Krusgraph cannot read it.", "Whether reports use the default model."]}


def _r5(ps: _Pass, runnable, jobs, models, refresh, sql: dict, c7_why: str | None) -> tuple[dict | None, str | None]:
    """R5: hours with no run, refresh or SQL statement on every day of the window; or why it was not concluded."""
    if c7_why:
        return None, "the hours without runs could not be concluded (see C7)."
    if not sql["complete"]:
        return None, "not every SQL endpoint of the workspace was read, so a statement may have run in any hour."
    facts = [jobs[i["id"]]["facts"] for i in runnable] + [refresh[m["id"]]["facts"] for m in models]
    busy, run_days = _busy(facts)
    idle = [h for h in range(24) if not busy[h] and not sql["hours"][h]]
    weekend = _weekend_days(ps)
    quiet_weekend = bool(weekend) and not any(d in run_days or d in sql["days"] for d in weekend)
    longest = max((_span(r) for r in _hour_ranges(idle)), default=0)
    if longest < R5_MIN_HOURS and not quiet_weekend:
        return None, None
    week = len(idle) * 7 + ((24 - len(idle)) * 2 if quiet_weekend else 0)
    ranges = _hour_ranges(idle)
    says = (f"Nothing Krusgraph can see ran or queried in this workspace between {', '.join(ranges)} UTC on any of "
            f"{ps.days} days" if idle else f"Something ran in every hour of the day in {ps.days} days")
    says += (f", and nothing on any of the {len(weekend)} weekend days." if quiet_weekend else ".")
    return {
        "rule": "R5", "title": "Hours with no activity Krusgraph can see (a capacity on around the clock?)", "class": "C",
        "basis": "indication", "item": {"name": "the capacity this workspace runs on", "type": "Capacity"},
        "condition": (f"No run, refresh or SQL statement in the same hours on every day of at least {C_DAYS} days, at "
                      f"least {R5_MIN_HOURS} hours in a row, or none on every weekend day; every run and every SQL "
                      "endpoint of the workspace read."),
        "not_checked": ("Whether the capacity is Active all the time, its SKU and its cost per day: they need "
                        "Capacity.Read.All or Azure Cost Management, which Krusgraph does not ask for."),
        "says": says,
        "evidence": {"idle_hours_utc": ranges, "weekend_days_without_activity": len(weekend) if quiet_weekend else 0,
                     "hours_a_week_without_activity": week, "share_of_week": round(week / 168, 3),
                     "sql_endpoints_read": [e["name"] for e in sql["endpoints"]],
                     "source": "Job Scheduler runs, Power BI refreshes, Query Insights"},
        "frees": {"hours_a_week": week, "level": "hours counted with no activity Krusgraph can see (not CU)",
                  "money": NO_MONEY,
                  "arithmetic": (f"On your own bill only: a pay-as-you-go capacity paused in these hours runs {168 - week} "
                                 "of 168 hours a week. A paused reserved capacity saves nothing, and a pause adds the "
                                 "remaining smoothed load to the bill (Microsoft Learn, pause-resume).")},
        "next_step": ("A person decides whether to pause the capacity in these hours (the Azure portal, or an automation "
                      "of your own). Krusgraph pauses nothing. Check first what it cannot see."),
        "cannot_see": ["Reports opened, Copilot and system load at those hours.",
                       "Other workspaces on the same capacity.", "Whether the capacity is paused already."],
    }, None


def _span(r: str) -> int:
    """"19:00-02:00" -> 7."""
    a, b = (int(x[:2]) for x in r.split("-"))
    return ((b - a) % 24) or 24


def _load(f: dict) -> dict | None:
    """The load a finding counted, as minutes per 30 days, and of what; None when it counted none."""
    fr = f.get("frees") or {}
    if fr.get("run_minutes_per_30_days") is not None:
        return {"minutes_per_30_days": fr["run_minutes_per_30_days"], "of": "run time"}
    if fr.get("refresh_minutes_per_30_days") is not None:
        return {"minutes_per_30_days": fr["refresh_minutes_per_30_days"], "of": "refresh time"}
    if fr.get("cpu_seconds_per_day") is not None:
        return {"minutes_per_30_days": round(fr["cpu_seconds_per_day"] * 30 / 60, 1), "of": "CPU time of SQL statements"}
    return None


def _says(f: dict, days: int) -> str:
    """One line per finding, from its own evidence."""
    if f.get("says"):
        return f["says"]
    name, ev, rule = (f.get("item") or {}).get("name"), f.get("evidence") or {}, f["rule"]
    if rule == "R1":
        fr = f["frees"]
        return (f"{name}: about {fr['statements_per_day']:g} statements and {fr['cpu_seconds_per_day']:g} CPU seconds a "
                f"day from {len(f['readers'])} steady reader(s), around the clock and at weekends.")
    if rule == "R3":
        return (f"{name} ran {ev['runs']['runs']} times ({ev['runs']['run_minutes']:g} minutes) in {days} days and writes to "
                f"{', '.join(ev['writes_to'])}, which nothing else in this workspace uses.")
    if rule == "R2":
        return (f"{name} was refreshed {ev['refreshes']['runs']} times ({ev['refreshes']['run_minutes']:g} minutes) in "
                f"{days} days; " + ("an unused-objects list names it." if f["class"] == "B" else
                                    "no report or data agent in this workspace uses it."))
    if rule == "R4":
        return f"{name}: nothing in this workspace reads or writes it."
    if rule == "R7":
        n = len(f.get("items") or []) + sum(len(g["items"]) for g in f.get("same_definition") or [])
        return f"{n} item(s) named like a test or a copy, or with the same definition as another."
    if rule == "R6":
        return f"{len(f['items'])} default semantic model(s): check the endpoint's sync setting."
    return f["title"]


def rank(findings: list[dict], days: int) -> list[dict]:
    """The findings in one order: evidence class, then load counted (most first), then rule and name; each with its
    rank, a one-line `says` and its `load`."""
    def key(f):
        load = (_load(f) or {}).get("minutes_per_30_days") or 0
        return (f["class"], -load, RULE_ORDER.index(f["rule"]), str((f.get("item") or {}).get("name") or "").lower())
    out = []
    for i, f in enumerate(sorted(findings, key=key), start=1):
        out.append({"rank": i, **{k: v for k, v in f.items() if k != "says"}, "says": _says(f, days), "load": _load(f)})
    return out
