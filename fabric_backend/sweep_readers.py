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
    "Whether something else Krusgraph can see explains the load (lineage, schedules, refreshes): not checked by this "
    "version, so R1 is shown without that last condition of the rule.",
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
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")
_GUIDISH = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")


def command_shape(text) -> str:
    """The command with its literals masked (strings, numbers, GUIDs as ?) and its whitespace collapsed: the shape of the
    statement, never a value from it."""
    s = _GUIDISH.sub("?", str(text or ""))
    s = _STRING.sub("?", s)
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
        "not_checked": "Whether something else Krusgraph can see (lineage, schedules) explains the load.",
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
