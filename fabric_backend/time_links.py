"""Links through time (round IOT1, 1 January 2027), behind the operator switch KRUSGRAPH_TIME_LINKS (off by default;
off, every answer is byte for byte as before).

A plan's relationships are key-based: a column of one table holds the key of another. A sensor reading belongs to an
operation in another way: through the machine AND the time, because the reading was taken between the operation's start
and its finish. No key says so, and a plain join gives many readings per operation, so every sum over the operations is
repeated. This module handles that one shape, by fixed rules, no AI:

    candidates(plan)                      which pairs of tables could be linked through a machine and a time (rule T1)
    count(plan, cand, execute, shift)     what the rows say: machines on both sides, as written and after one stated
                                          normalisation; operations with and without readings; readings per operation
    ask(cand, counts)                     what only a person knows: is it the same machine, and how far apart the clocks are
    split_confirmed(confirmed)            the person's yes, as an entry of `confirmed` with a "time" key
    view(plan, link, target)              the drafted T-SQL view: the readings are first brought down to one row per
                                          operation, then joined, so no operation is repeated; work and waiting minutes
    reading(plan, link, execute)          waiting and work per machine and per customer, with options for a person
    analyses(plan, link, execute)         which deeper analyses the rows support, which they do not, and why

Rule T1. An event table has one time column and a column that names a machine; an interval table has a start and an end
time column and a column that names a machine. Names decide (EVENT_WORDS, START_WORDS, END_WORDS, RESOURCE_WORDS) and the
types must be time types. Nothing is linked by the rule alone: the counts come first, and then a person's yes.

What it does not do. It does not know the time zone of a column: it asks, and takes one fixed shift in minutes, which
is wrong for a period that crosses a clock change. It does not read whole-number dates (20261102) as times: such columns
are converted first. It does not read a stream or an eventhouse: the readings are in a table of the source. It shows what
goes together, never why: every option in `reading` is for a person to decide, with what to check first.

Only read-only counting statements are run. The view is written by create_views, after its dry run, with dry_run=false.
"""
from __future__ import annotations

import os
import re

from .dialects import TSQL, Dialect
from .evidence import qi
from .infer import Plan, PlanInputError

SWITCH = "KRUSGRAPH_TIME_LINKS"
RULE = "T1"
_ON = {"1", "true", "yes", "on"}
TIME_TYPES = {"datetime", "datetime2", "smalldatetime", "datetimeoffset", "timestamp", "timestamp_ntz", "timestamp_ltz"}
NUMBER_TYPES = {"decimal", "numeric", "float", "real", "double", "int", "integer", "bigint", "smallint", "tinyint", "money"}
RESOURCE_WORDS = ("machine", "workcentre", "workcenter", "resource", "asset", "device", "equipment", "station")
START_WORDS = {"start", "started", "begin", "began", "from"}
END_WORDS = {"end", "ended", "finish", "finished", "stop", "stopped", "to", "until"}
UTC_WORDS = {"utc", "gmt", "zulu"}
STOP_WORDS = {"stopped", "stop", "down", "fault", "error", "alarm", "failure", "off"}
MAX_CANDIDATES = 4
MAX_MEASURES = 6
MAX_SHIFT = 14 * 60
TOP = 5
STANDS_OUT_SHARE = 0.5        # a machine stands out when it holds at least this share of the waiting ...
STANDS_OUT_TIMES = 2.0        # ... and at least this many times its share of the operations
MIN_STOPS = 20                # stops on one machine before a model of an early sign is worth training
NORM = "trimmed, upper case, spaces, dashes and underscores removed"


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


# ------------------------------------------------------------------ names and types ------------------------------------

def _words(name: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Za-z][a-z]*|[0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(name)))]


def _type(c) -> str:
    return str(c.data_type or "").lower().split("(")[0].strip()


def _is_resource(name: str) -> bool:
    joined = "".join(_words(name))
    return any(w in joined for w in RESOURCE_WORDS)


def _norm_sql(expr: str) -> str:
    return f"UPPER(REPLACE(REPLACE(REPLACE(LTRIM(RTRIM({expr})), '-', ''), ' ', ''), '_', ''))"


def _table(plan: Plan, name: str):
    for t in plan.schema:
        if t.name.lower() == str(name).lower():
            return t
    raise PlanInputError(f"time link: no table {name!r} in the schema")


def _col(t, name: str, time: bool = False) -> str:
    for c in t.columns:
        if c.name.lower() == str(name).lower():
            if time and _type(c) not in TIME_TYPES:
                raise PlanInputError(f"time link: {t.name}.{c.name} is {c.data_type}, not a time column; convert it to a "
                                     "timestamp first (a whole-number date such as 20261102 is not read as a time)")
            return c.name
    raise PlanInputError(f"time link: no column {name!r} in {t.name}")


def _shape(t) -> dict:
    """The time and machine columns of a table, by name and type."""
    times = [c.name for c in t.columns if _type(c) in TIME_TYPES]
    starts = [c for c in times if set(_words(c)) & START_WORDS]
    ends = [c for c in times if set(_words(c)) & END_WORDS and c not in starts]
    return {"times": times, "starts": starts, "ends": ends,
            "resources": [c.name for c in t.columns if _is_resource(c.name) and _type(c) not in TIME_TYPES]}


def candidates(plan: Plan) -> list[dict]:
    """Rule T1 over the plan's tables: every event table with every interval table, at most MAX_CANDIDATES, in the
    schema's order. A table's machine column that is in a relationship of the plan comes first."""
    linked = {(r.source, c) for r in plan.relationships for c in r.source_cols}
    events, intervals = [], []
    for t in plan.schema:
        s = _shape(t)
        res = sorted(s["resources"], key=lambda c: (t.name, c) not in linked)
        if not res:
            continue
        if s["starts"] and s["ends"]:
            intervals.append((t, s["starts"][0], s["ends"][0], res[0]))
        elif len(s["times"]) == 1:
            events.append((t, s["times"][0], res[0]))
    out = []
    for e, at, eres in events:
        for i, start, end, ires in intervals:
            if e.name != i.name:
                out.append(_link(plan, e.name, at, i.name, start, end, [eres, ires], None))
    return out[:MAX_CANDIDATES]


def _link(plan: Plan, event: str, at: str, interval: str, start: str, end: str, on: list[str], shift) -> dict:
    e, i = _table(plan, event), _table(plan, interval)
    key = list((plan.keys.get(i.name) or [[]])[0])
    return {"rule": RULE, "event": e.name, "at": _col(e, at, True), "interval": i.name, "from": _col(i, start, True),
            "to": _col(i, end, True), "on": [_col(e, on[0]), _col(i, on[1])], "shift_minutes": shift, "key": key,
            "event_key": list((plan.keys.get(e.name) or [[]])[0])}


def confirmed_entry(cand: dict, shift: int | None = None) -> dict:
    """The entry a person passes in `confirmed` to say yes; shift_minutes is theirs to fill in."""
    return {"time": {"event": cand["event"], "at": cand["at"], "interval": cand["interval"], "from": cand["from"],
                     "to": cand["to"], "on": list(cand["on"]), "shift_minutes": cand["shift_minutes"] if shift is None else shift}}


def split_confirmed(confirmed: list[dict] | None) -> tuple[list[dict] | None, list[dict]]:
    """(the other confirmed entries, the time entries). With the switch off nothing is split."""
    if not enabled() or not confirmed:
        return confirmed, []
    rest = [c for c in confirmed if not (isinstance(c, dict) and "time" in c)]
    return (rest or None), [c["time"] for c in confirmed if isinstance(c, dict) and "time" in c]


def resolve(plan: Plan, entry: dict) -> dict:
    """A confirmed time entry as a link over this plan, or PlanInputError saying what is wrong with it."""
    if not isinstance(entry, dict):
        raise PlanInputError("time link: the entry must be an object")
    missing = [k for k in ("event", "at", "interval", "from", "to", "on", "shift_minutes") if entry.get(k) is None]
    if missing:
        raise PlanInputError("time link: the entry lacks " + ", ".join(missing) + ". shift_minutes is how many minutes are "
                             "added to the event's time to give the interval's clock (0 when both clocks are the same)")
    on = entry["on"]
    if not (isinstance(on, (list, tuple)) and len(on) == 2):
        raise PlanInputError('time link: "on" names two columns, the event table\'s machine column and the interval table\'s')
    try:
        shift = int(entry["shift_minutes"])
    except (TypeError, ValueError):
        raise PlanInputError("time link: shift_minutes must be a whole number of minutes") from None
    if abs(shift) > MAX_SHIFT or isinstance(entry["shift_minutes"], bool):
        raise PlanInputError(f"time link: shift_minutes must be between -{MAX_SHIFT} and {MAX_SHIFT}")
    link = _link(plan, entry["event"], entry["at"], entry["interval"], entry["from"], entry["to"], list(on), shift)
    if not link["key"]:
        raise PlanInputError(f"time link: {link['interval']} has no key in the plan, so there is no row to bring the "
                             "readings down to; give its key first")
    return link


# ------------------------------------------------------------------ the SQL ------------------------------------------

def _names(plan: Plan, link: dict, d: Dialect) -> dict:
    s = plan.schema.schema
    return {"e": d.table(s, link["event"]), "i": d.table(s, link["interval"]), "at": qi(link["at"]),
            "from": qi(link["from"]), "to": qi(link["to"]), "eres": qi(link["on"][0]), "ires": qi(link["on"][1])}


def _window(n: dict, shift: int) -> str:
    """The reading's time, moved to the interval's clock, lies from the start up to the finish. Written with the shift on
    the interval's side, so the reading's own column stays bare."""
    return (f"e.{n['at']} >= DATEADD(MINUTE, {-shift}, o.{n['from']}) AND e.{n['at']} < DATEADD(MINUTE, {-shift}, o.{n['to']})")


def _machines(n: dict) -> str:
    return (f"SELECT DISTINCT e.{n['eres']} AS written, {_norm_sql('e.' + n['eres'])} AS machine\n    FROM {n['e']} AS e\n"
            f"    WHERE e.{n['eres']} IS NOT NULL")


def _per_operation(plan: Plan, link: dict, d: Dialect, select: str) -> str:
    n = _names(plan, link, d)
    key = ", ".join(f"o.{qi(k)}" for k in link["key"])
    return (f"SELECT {key}, {select}\n    FROM {n['i']} AS o\n"
            f"    JOIN machine_names AS m ON m.machine = {_norm_sql('o.' + n['ires'])}\n"
            f"    JOIN {n['e']} AS e ON e.{n['eres']} = m.written\n"
            f"     AND {_window(n, int(link['shift_minutes'] or 0))}\n"
            f"    GROUP BY {key}")


def count_sql(plan: Plan, link: dict, d: Dialect = TSQL) -> dict[str, str]:
    """The counting statements, by name. Counts only: no row value comes back."""
    n = _names(plan, link, d)
    key = ", ".join(qi(k) for k in link["key"])
    on_key = " AND ".join(f"r.{qi(k)} = o.{qi(k)}" for k in link["key"])
    out = {
        "event": (f"SELECT COUNT_BIG(*) AS n, COUNT(DISTINCT e.{n['eres']}) AS machines, "
                  f"DATEDIFF(MINUTE, MIN(e.{n['at']}), MAX(e.{n['at']})) AS span_minutes FROM {n['e']} AS e"),
        "interval": (f"SELECT COUNT_BIG(*) AS n, COUNT(DISTINCT o.{n['ires']}) AS machines, "
                     f"DATEDIFF(MINUTE, MIN(o.{n['from']}), MAX(o.{n['to']})) AS span_minutes, "
                     f"SUM(CASE WHEN o.{n['to']} < o.{n['from']} THEN 1 ELSE 0 END) AS ends_before_start, "
                     f"SUM(CASE WHEN o.{n['from']} IS NULL OR o.{n['to']} IS NULL THEN 1 ELSE 0 END) AS without_time "
                     f"FROM {n['i']} AS o"),
        "machines": (f"SELECT COUNT_BIG(*) AS n, SUM(CASE WHEN x.written > 0 THEN 1 ELSE 0 END) AS as_written, "
                     f"SUM(CASE WHEN x.normalised > 0 THEN 1 ELSE 0 END) AS normalised FROM (\n"
                     f"  SELECT i.machine, (SELECT COUNT_BIG(*) FROM {n['e']} AS e WHERE e.{n['eres']} = i.machine) AS written,\n"
                     f"         (SELECT COUNT_BIG(*) FROM (SELECT DISTINCT {_norm_sql('e.' + n['eres'])} AS machine FROM {n['e']} AS e) AS en\n"
                     f"          WHERE en.machine = {_norm_sql('i.machine')}) AS normalised\n"
                     f"  FROM (SELECT DISTINCT o.{n['ires']} AS machine FROM {n['i']} AS o WHERE o.{n['ires']} IS NOT NULL) AS i) AS x"),
        "duplicates": f"SELECT COUNT_BIG(*) AS n FROM (SELECT {key} FROM {n['i']} GROUP BY {key} HAVING COUNT_BIG(*) > 1) AS x",
        "match": (f"WITH machine_names AS (\n    {_machines(n)}\n),\nreadings_per_operation AS (\n    "
                  f"{_per_operation(plan, link, d, 'COUNT_BIG(*) AS readings')}\n)\n"
                  f"SELECT COUNT_BIG(*) AS operations, COUNT(r.readings) AS with_readings, "
                  f"COALESCE(SUM(r.readings), 0) AS pairs, COALESCE(MAX(r.readings), 0) AS most\n"
                  f"FROM {n['i']} AS o\nLEFT JOIN readings_per_operation AS r ON {on_key}"),
    }
    if link["event_key"]:
        ek = ", ".join(f"e.{qi(k)}" for k in link["event_key"])
        out["events_matched"] = (
            f"WITH machine_names AS (\n    {_machines(n)}\n)\n"
            f"SELECT COUNT_BIG(*) AS matched, SUM(CASE WHEN x.n > 1 THEN 1 ELSE 0 END) AS in_several FROM (\n"
            f"    SELECT {ek}, COUNT_BIG(*) AS n\n    FROM {n['i']} AS o\n"
            f"    JOIN machine_names AS m ON m.machine = {_norm_sql('o.' + n['ires'])}\n"
            f"    JOIN {n['e']} AS e ON e.{n['eres']} = m.written\n     AND {_window(n, int(link['shift_minutes'] or 0))}\n"
            f"    GROUP BY {ek}) AS x")
    return out


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _one(execute, sql: str) -> dict:
    rows = list(execute(sql))
    return dict(rows[0]) if rows else {}


def count(plan: Plan, link: dict, execute, d: Dialect = TSQL) -> dict:
    """What the rows say about a candidate or a link, with the shift it carries (none: 0). Counts only."""
    q = count_sql(plan, link, d)
    e, i, m = _one(execute, q["event"]), _one(execute, q["interval"]), _one(execute, q["machines"])
    dup = _int(_one(execute, q["duplicates"]).get("n")) if link["key"] else None
    out = {"shift_minutes": int(link["shift_minutes"] or 0),
           "event": {"rows": _int(e.get("n")), "machines": _int(e.get("machines")), "days": round(_int(e.get("span_minutes")) / 1440, 1)},
           "interval": {"rows": _int(i.get("n")), "machines": _int(i.get("machines")), "days": round(_int(i.get("span_minutes")) / 1440, 1),
                        "ends_before_start": _int(i.get("ends_before_start")), "without_time": _int(i.get("without_time")),
                        "duplicate_keys": dup},
           "machines": {"in_interval_table": _int(m.get("n")), "equal_as_written": _int(m.get("as_written")),
                        "equal_after_normalising": _int(m.get("normalised")), "normalised": NORM}}
    if link["key"] and not dup:
        k = _one(execute, q["match"])
        ops, with_r, pairs = _int(k.get("operations")), _int(k.get("with_readings")), _int(k.get("pairs"))
        out["match"] = {"operations": ops, "with_readings": with_r, "without_readings": ops - with_r, "pairs": pairs,
                        "most_readings_on_one": _int(k.get("most")),
                        "readings_per_operation": round(pairs / with_r, 1) if with_r else 0.0}
        if "events_matched" in q:
            x = _one(execute, q["events_matched"])
            out["match"].update(readings_matched=_int(x.get("matched")), readings_in_several=_int(x.get("in_several")),
                                readings_in_none=out["event"]["rows"] - _int(x.get("matched")))
    return out


def ask(link: dict, counts: dict) -> list[dict]:
    """What only a person knows, with the counts that go with each question."""
    m, out = counts["machines"], []
    if m["equal_as_written"] < m["in_interval_table"]:
        out.append({"about": "machine",
                    "question": (f"Is {link['event']}.{link['on'][0]} the same machine as {link['interval']}.{link['on'][1]}? "
                                 f"{m['equal_as_written']} of {m['in_interval_table']} are written the same; "
                                 f"{m['equal_after_normalising']} of {m['in_interval_table']} are the same once both are {NORM}.")})
    says = [bool(set(_words(link[k])) & UTC_WORDS) for k in ("at", "from")]
    clue = (f"{link['event']}.{link['at']} says UTC and {link['interval']}.{link['from']} does not. " if says[0] and not says[1]
            else f"{link['interval']}.{link['from']} says UTC and {link['event']}.{link['at']} does not. " if says[1] and not says[0] else "")
    out.append({"about": "clock",
                "question": (clue + f"How many minutes are added to {link['event']}.{link['at']} to give the clock of "
                             f"{link['interval']}.{link['from']}? Say it as shift_minutes: 0 when both clocks are the same. "
                             "One fixed shift is taken for all rows, so a period that crosses a clock change needs two runs.")})
    return out


def _state(link: dict, counts: dict) -> str:
    i = counts["interval"]
    if not link["key"]:
        return "blocked: the interval table has no key in the plan"
    if i["duplicate_keys"]:
        return "blocked: the interval table's key is not unique in the rows"
    if not counts["machines"]["equal_after_normalising"]:
        return "finding: no machine is the same on both sides"
    if not counts.get("match", {}).get("with_readings"):
        return "finding: no reading falls inside an interval with this shift"
    return "for your yes" if link["shift_minutes"] is None else "confirmed"


def _same(c: dict, e: dict) -> bool:
    return all(str(c[k]).lower() == str(e.get(k, "")).lower() for k in ("event", "interval", "at", "from", "to"))


def suggest(plan: Plan, execute, entries: list[dict] | None = None, d: Dialect = TSQL) -> dict | None:
    """The block suggest_relationships adds: each T1 candidate, counted (with the shift of a confirmed entry for it, else
    none), its questions and the entry that says yes. None when no table has the shape."""
    found = candidates(plan)
    if not found:
        return None
    out = []
    for c in found:
        said = next((e for e in entries or [] if isinstance(e, dict) and _same(c, e)), None)
        if said is not None:
            c = resolve(plan, said)
        k = count(plan, c, execute, d)
        out.append({"rule": RULE, "event": {"table": c["event"], "time": c["at"], "machine": c["on"][0]},
                    "interval": {"table": c["interval"], "from": c["from"], "to": c["to"], "machine": c["on"][1], "key": c["key"]},
                    "why": (f"{c['event']} has one time column and a machine column; {c['interval']} has a start, an end and a "
                            "machine column. No key links them: a row belongs to another through the machine and the time."),
                    "counts": k, "state": _state(c, k), "ask": ask(c, k), "confirmed": confirmed_entry(c)})
    return {"candidates": out,
            "note": ("Not relationships of the plan: a link through time is used only in the view create_views drafts once the "
                     "entry is passed in confirmed with shift_minutes filled in. Joined as they are, an operation is repeated "
                     "once per reading; the view first brings the readings down to one row per operation.")}


# ------------------------------------------------------------------ the view ------------------------------------------

def _measures(plan: Plan, link: dict) -> list[str]:
    e = _table(plan, link["event"])
    skip = {c.lower() for c in [link["at"], link["on"][0], *link["event_key"]]}
    return [c.name for c in e.columns if _type(c) in NUMBER_TYPES and c.name.lower() not in skip][:MAX_MEASURES]


def view_name(link: dict, with_event: bool = False) -> str:
    """vw_<interval table>_readings. `with_event` puts the event table in the name too: add_views asks for it when two
    entries are for the same interval table, so each gets its own view."""
    part = link["interval"] + ("_" + link["event"] if with_event else "")
    return "vw_" + re.sub(r"[^A-Za-z0-9_]", "_", part) + "_readings"


def added_columns(plan: Plan, link: dict) -> dict:
    """The names of the columns the view adds, none equal (whatever the case) to a column of the interval table or to one
    another: a name that is taken gets _2, _3, ... So a table that already has work_minutes keeps it, and the view's own
    is work_minutes_2."""
    taken = {c.name.lower() for c in _table(plan, link["interval"]).columns}

    def free(name: str) -> str:
        out, n = name, 1
        while out.lower() in taken:
            n += 1
            out = f"{name}_{n}"
        taken.add(out.lower())
        return out

    out = {"work": free("work_minutes"), "wait": free("wait_minutes") if len(link["key"]) > 1 else None,
           "readings": free("readings")}
    out["measures"] = [(m, free(m + "_avg"), free(m + "_max")) for m in _measures(plan, link)]
    return out


def _earlier_finish(link: dict, n: dict) -> str:
    """The latest finish among the operations before this one in the same order. Rows are ordered by start and then by the
    whole key, so two that start together always come in the same order."""
    part = ", ".join(f"o.{qi(k)}" for k in link["key"][:-1])
    order = ", ".join([f"o.{n['from']}", *(f"o.{qi(k)}" for k in link["key"])])
    return (f"MAX(o.{n['to']}) OVER (PARTITION BY {part} ORDER BY {order} "
            "ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)")


def select_sql(plan: Plan, link: dict, d: Dialect = TSQL) -> tuple[str, list[str]]:
    """The view's SELECT and its columns: one row per row of the interval table. No column name is written in a comment:
    a name may hold a line break, and a comment ends there."""
    n = _names(plan, link, d)
    i = _table(plan, link["interval"])
    new = added_columns(plan, link)
    agg = [f"COUNT_BIG(*) AS {qi(new['readings'])}"] + [x for m, avg, mx in new["measures"]
                                                        for x in (f"AVG(e.{qi(m)}) AS {qi(avg)}", f"MAX(e.{qi(m)}) AS {qi(mx)}")]
    cols = [c.name for c in i.columns]
    extra = [new["work"]]
    work = f"DATEDIFF(MINUTE, o.{n['from']}, o.{n['to']}) AS {qi(new['work'])}"
    wait = ""
    if new["wait"]:
        before = _earlier_finish(link, n)
        wait = (",\n       -- waiting: from the latest finish among the earlier operations of the same order to this start; "
                "0 when it starts before that finish; empty for the first one\n"
                f"       CASE WHEN o.{n['from']} < {before} THEN 0\n"
                f"            ELSE DATEDIFF(MINUTE, {before}, o.{n['from']}) END AS {qi(new['wait'])}")
        extra.append(new["wait"])
    r_cols = [new["readings"]] + [c for _, avg, mx in new["measures"] for c in (avg, mx)]
    on_key = " AND ".join(f"r.{qi(k)} = o.{qi(k)}" for k in link["key"])
    sql = (f"WITH machine_names AS (\n    -- how each machine is written in the readings, and the same name {NORM}\n"
           f"    {_machines(n)}\n),\nreadings_per_operation AS (\n"
           f"    -- the readings brought down to one row per operation, before anything is joined to it\n"
           f"    {_per_operation(plan, link, d, ', '.join(agg))}\n)\n"
           f"SELECT {', '.join('o.' + qi(c) for c in cols)},\n       {work}{wait},\n       "
           f"{', '.join('r.' + qi(c) for c in r_cols)}\n"
           f"FROM {n['i']} AS o\nLEFT JOIN readings_per_operation AS r ON {on_key}")
    return sql, cols + extra + r_cols


def view(plan: Plan, link: dict, target: str = "krusgraph", d: Dialect = TSQL, name: str | None = None) -> dict:
    """The drafted view, in the shape of views.statements' entries, so create_views shows and writes it the same way."""
    sql, cols = select_sql(plan, link, d)
    shift = int(link["shift_minutes"])
    why = (f"one row per {link['interval']} row, with the readings of {link['event']} taken on the same machine between "
           f"{link['from']} and {link['to']} ({link['at']} moved {shift} minutes), counted and averaged per row first; "
           "an operation without a reading keeps its row with empty reading columns")
    name = name or view_name(link)
    return {"name": name, "sql": f"CREATE OR ALTER VIEW {d.table(target, name)} AS\n{sql}",
            "tables": [link["interval"], link["event"]], "why": why, "columns": cols, "rule": RULE,
            "shift_minutes": shift}


def add_views(plan: Plan, entries: list[dict], stmts: dict, execute, d: Dialect = TSQL) -> list[dict]:
    """create_views with confirmed time entries: one view per entry is added to views.statements' answer (so the dry run
    shows it and dry_run=false writes it with the others), and what the rows say about each is returned. A link whose
    counts block it (no key, a key that is not unique, no machine in common, no reading inside an interval) raises
    PlanInputError, so nothing is written for it. One entry keeps the name vw_<interval table>_readings; entries for the
    same interval table get the event table in the name too; a name that is still taken is refused, since the later
    view would replace the earlier one."""
    said = []
    links = [resolve(plan, e) for e in entries]
    plain = [view_name(x) for x in links]
    names = [view_name(x, with_event=plain.count(p) > 1) for x, p in zip(links, plain)]
    used = {str(v["name"]).lower() for v in stmts["views"]}
    for link, name in zip(links, names):
        if name.lower() in used:
            raise PlanInputError(f"time link {link['event']} -> {link['interval']}: its view would be named {name}, and that "
                                 "name is already used by another view here; the later one would replace the earlier. "
                                 "Leave one of the two out")
        used.add(name.lower())
    for link, name in zip(links, names):
        k = count(plan, link, execute, d)
        state = _state(link, k)
        if state != "confirmed":
            raise PlanInputError(f"time link {link['event']} -> {link['interval']}: {state}; no view is drafted")
        v = view(plan, link, stmts["schema"], d, name)
        stmts["views"] = [*stmts["views"], v]
        m = k["match"]
        said.append({"view": v["name"], "rule": RULE, "shift_minutes": link["shift_minutes"], "rows": m["operations"],
                     "counts": k,
                     "says": (f"One row per row of {link['interval']}: {m['operations']}. Joined as they are, the "
                              f"{m['operations']} rows would become {m['pairs'] + m['without_readings']}. "
                              f"{m['without_readings']} have no reading and keep their row.")})
    return said


def lead_time(plan: Plan, entries: list[dict], execute, d: Dialect = TSQL) -> list[dict]:
    """analysis_plan with confirmed time entries: per entry, waiting and work with the options, and the deeper analyses."""
    out = []
    for e in entries:
        link = resolve(plan, e)
        out.append({"link": confirmed_entry(link), **reading(plan, link, execute, d), "deeper": analyses(plan, link, execute, d)})
    return out


# ------------------------------------------------------------------ waiting and work --------------------------------

def _customer_path(plan: Plan, start: str) -> tuple[list, str] | None:
    """The many-to-one relationships from `start` to a customer master (cross_match's masters), shortest first."""
    from . import cross_match
    masters = {v["table"] for v in cross_match.sides(plan.schema).values()}
    seen, queue = {start}, [(start, [])]
    while queue:
        at, path = queue.pop(0)
        if at in masters and path:
            return path, at
        for r in plan.relationships:
            if r.source == at and r.target not in seen:
                seen.add(r.target)
                queue.append((r.target, path + [r]))
    return None


def reading_sql(plan: Plan, link: dict, d: Dialect = TSQL) -> dict[str, str]:
    """Waiting and work per machine, and waiting per customer, over the view's own SELECT (the view need not exist)."""
    body, cols = select_sql(plan, link, d)
    new = added_columns(plan, link)
    if not new["wait"]:
        return {}
    ires = qi(link["on"][1])
    wk, wt, rd = (f"v.{qi(new[k])}" for k in ("work", "wait", "readings"))
    n = _names(plan, link, d)
    head, _, select = body.rpartition("\nSELECT ")
    base = f"{head},\nper_operation AS (\nSELECT {select}\n)\n"
    out = {"machines": (base + f"SELECT v.{ires} AS machine, COUNT_BIG(*) AS operations, SUM({wk}) AS work_minutes, "
                        f"COALESCE(SUM({wt}), 0) AS wait_minutes, COALESCE(SUM({rd}), 0) AS readings\n"
                        f"FROM per_operation AS v\nGROUP BY v.{ires}"),
           "overlaps": (f"SELECT COUNT_BIG(*) AS overlaps\nFROM (\n    SELECT o.{n['from']} AS started, "
                        f"{_earlier_finish(link, n)} AS earlier_finish\n    FROM {n['i']} AS o\n) AS x\n"
                        "WHERE x.started < x.earlier_finish")}
    found = _customer_path(plan, link["interval"])
    if found:
        path, master = found
        s, joins, prev = plan.schema.schema, [], "v"
        for n, r in enumerate(path):
            a = f"t{n}"
            on = " AND ".join(f"{a}.{qi(tc)} = {prev}.{qi(sc)}" for sc, tc in zip(r.source_cols, r.target_cols))
            joins.append(f"JOIN {d.table(s, r.target)} AS {a} ON {on}")
            prev = a
        key = list((plan.keys.get(master) or [[]])[0])
        if key:
            sel = ", ".join(f"{prev}.{qi(k)}" for k in key)
            out["customers"] = (base + f"SELECT {sel}, COUNT(DISTINCT {_concat([f't0.{qi(k)}' for k in path[0].target_cols], d)}) AS orders, "
                                f"COALESCE(SUM({wt}), 0) AS wait_minutes, SUM({wk}) AS work_minutes\n"
                                f"FROM per_operation AS v\n" + "\n".join(joins) + f"\nGROUP BY {sel}")
    return out


def _concat(parts: list[str], d: Dialect) -> str:
    cast = [f"CAST({p} AS VARCHAR(200))" for p in parts]
    return cast[0] if len(cast) == 1 else "CONCAT(" + ", '|', ".join(cast) + ")"


def reading(plan: Plan, link: dict, execute, d: Dialect = TSQL) -> dict:
    """Waiting and work per machine and per customer, what stands out by the stated rule, and options for a person."""
    q = reading_sql(plan, link, d)
    if not q:
        return {"note": f"{link['interval']} has a one-column key, so there is no order to follow an operation in: no waiting is computed."}
    rows = sorted((dict(r) for r in execute(q["machines"])), key=lambda r: (-_int(r["wait_minutes"]), str(r["machine"])))
    ops = sum(_int(r["operations"]) for r in rows)
    wait = sum(_int(r["wait_minutes"]) for r in rows)
    work = sum(_int(r["work_minutes"]) for r in rows)
    machines = [{"machine": r["machine"], "operations": _int(r["operations"]),
                 "work_hours": round(_int(r["work_minutes"]) / 60, 1), "wait_hours": round(_int(r["wait_minutes"]) / 60, 1),
                 "work_hours_per_operation": round(_int(r["work_minutes"]) / 60 / max(1, _int(r["operations"])), 2),
                 "wait_hours_per_operation": round(_int(r["wait_minutes"]) / 60 / max(1, _int(r["operations"])), 2),
                 "share_of_waiting": round(_int(r["wait_minutes"]) / wait, 3) if wait else 0.0,
                 "share_of_operations": round(_int(r["operations"]) / ops, 3) if ops else 0.0} for r in rows]
    top = machines[0] if machines else None
    stands = bool(top and top["share_of_waiting"] >= STANDS_OUT_SHARE
                  and top["share_of_waiting"] >= STANDS_OUT_TIMES * top["share_of_operations"])
    overlaps = _int(_one(execute, q["overlaps"]).get("overlaps"))
    out = {"what": ("Work is the time from an operation's start to its finish. Waiting is the time from the latest finish "
                    "among the earlier operations of the same order to its own start, and 0 when it starts before that "
                    "finish; the wait before an order's first operation is not in it. "
                    f"{overlaps} operation{'' if overlaps == 1 else 's'} start before an earlier one of the same order has "
                    "finished; their waiting is counted as 0."),
           "overlaps": overlaps,
           "totals": {"operations": ops, "work_hours": round(work / 60, 1), "wait_hours": round(wait / 60, 1)},
           "machines": machines,
           "stands_out": ({"machine": top["machine"], "share_of_waiting": top["share_of_waiting"],
                           "share_of_operations": top["share_of_operations"]} if stands else None),
           "rule": (f"A machine stands out when it holds at least {int(STANDS_OUT_SHARE * 100)} % of the waiting and at least "
                    f"{STANDS_OUT_TIMES:g} times its share of the operations.")}
    if "customers" in q:
        cust = sorted((dict(r) for r in execute(q["customers"])), key=lambda r: (-_int(r["wait_minutes"]), str(list(r.values())[:2])))
        key = [k for k in (cust[0] if cust else {}) if k not in ("orders", "wait_minutes", "work_minutes")]
        held = sum(_int(r["wait_minutes"]) for r in cust[:TOP])
        out["customers"] = {"count": len(cust), "top": [{"customer": {k: r[k] for k in key}, "orders": _int(r["orders"]),
                                                         "wait_hours": round(_int(r["wait_minutes"]) / 60, 1),
                                                         "share_of_waiting": round(_int(r["wait_minutes"]) / wait, 3) if wait else 0.0}
                                                        for r in cust[:TOP]],
                            "top_share_of_waiting": round(held / wait, 3) if wait else 0.0,
                            "path": [f"{r.source} -> {r.target}" for r in _customer_path(plan, link["interval"])[0]]}
    out["options"] = _options(out)
    out["honest"] = ("These numbers show what goes together. They do not show why. Each option is for a person to decide, "
                     "after the check named with it.")
    return out


def _options(r: dict) -> list[dict]:
    """Options for a person, by fixed texts, only when a machine stands out."""
    s = r.get("stands_out")
    if not s:
        return []
    m = s["machine"]
    out = [{"option": f"Look after {m} before its next stop.",
            "check_first": (f"Ask the people at {m} what happened at each stop, and compare the readings before a stop with "
                            "the readings at other times. A rise before a stop is a sign to look at, not a cause.")},
           {"option": f"Move or re-plan operations that need not pass {m}.",
            "check_first": "Ask planning which operations can run elsewhere, and what that does to the other machines' queues."}]
    if r.get("customers", {}).get("top"):
        out.append({"option": f"Tell the {len(r['customers']['top'])} customers whose orders wait the most.",
                    "check_first": ("Compare with the delivery dates promised to them: an order can wait and still be on time. "
                                    "A customer without a match in the CRM is not reached through it.")})
    return out


# ------------------------------------------------------------------ deeper analyses ---------------------------------

def _stops(plan: Plan, link: dict, execute, d: Dialect) -> dict | None:
    """Episodes of a stop state in the event table: a text column with a value that reads as a stop (STOP_WORDS).
    Counts per machine; None when no column has such a value."""
    e = _table(plan, link["event"])
    n = _names(plan, link, d)
    for c in e.columns:
        if _type(c) in TIME_TYPES or _type(c) in NUMBER_TYPES or c.name.lower() in {x.lower() for x in (link["on"][0], *link["event_key"])}:
            continue
        col = qi(c.name)
        values = list(execute(d.select(f"e.{col} AS v", f" FROM {n['e']} AS e WHERE e.{col} IS NOT NULL", 12, distinct=True)))
        if len(values) > 10:
            continue
        stop = [str(v["v"]) for v in values if str(v["v"]).strip().lower() in STOP_WORDS]
        if not stop:
            continue
        lit = ", ".join("'" + v.replace("'", "''") + "'" for v in stop)
        sql = (f"SELECT x.machine, COUNT_BIG(*) AS stops FROM (\n"
               f"    SELECT e.{n['eres']} AS machine, e.{col} AS now_state,\n"
               f"           LAG(e.{col}) OVER (PARTITION BY e.{n['eres']} ORDER BY e.{n['at']}) AS state_before\n"
               f"    FROM {n['e']} AS e) AS x\n"
               f"WHERE x.now_state IN ({lit}) AND (x.state_before IS NULL OR x.state_before NOT IN ({lit}))\nGROUP BY x.machine")
        per = sorted((_int(r["stops"]) for r in execute(sql)), reverse=True)
        return {"column": c.name, "stops": sum(per), "machines_with_stops": len(per), "most_on_one_machine": per[0] if per else 0}
    return None


def analyses(plan: Plan, link: dict, execute, d: Dialect = TSQL) -> dict:
    """Four deeper analyses of lead time: which the rows support, which they do not, and why. The thresholds for orders,
    weeks and customers are those of Krusgraph's analysis notebooks (advanced_stages). Suggestions only: no notebook is
    drafted for them here, and nothing is run."""
    from . import advanced_stages as A
    n = _names(plan, link, d)
    k = count(plan, link, execute, d)
    weeks = round(k["interval"]["days"] / 7, 1)
    orders = k["interval"]["rows"]
    if len(link["key"]) > 1:
        part = ", ".join(qi(x) for x in link["key"][:-1])
        orders = _int(_one(execute, f"SELECT COUNT_BIG(*) AS n FROM (SELECT DISTINCT {part} FROM {n['i']}) AS x").get("n"))
    found = _customer_path(plan, link["interval"])
    customers = None
    if found:
        path = found[0]
        cols = ", ".join(qi(c) for c in path[-1].source_cols)
        customers = _int(_one(execute, f"SELECT COUNT_BIG(*) AS n FROM (SELECT DISTINCT {cols} FROM "
                                       f"{d.table(plan.schema.schema, path[-1].source)}) AS x").get("n"))
    stops = _stops(plan, link, execute, d)
    out = []

    def add(key, name, supported, why, needs, method):
        out.append({"analysis": key, "name": name, "supported": supported, "why": why, "needs": needs, "method": method})

    ok = orders >= A.MIN_ORDERS
    add("L1", "What goes together with long lead time", "yes" if ok else "no",
        (f"{orders} orders with a start and a finish; it starts at {A.MIN_ORDERS}." if ok else
         f"Too few orders: {orders}; it starts at {A.MIN_ORDERS}."),
        "one row per order: its lead time, and what is known before it starts (which machines it passes, the item, the "
        "quantity, the weekday)",
        f"descriptive, as in {A.TITLES['drivers']}: shares and averages per value, no model. It shows what goes together, not why.")
    if not stops:
        add("L2", "An early sign before a stop", "no", "No column of the readings has a value that reads as a stop.",
            "a column that says when the machine is stopped, or a list of the stops with their times", "none")
    else:
        enough = stops["most_on_one_machine"] >= MIN_STOPS
        add("L2", "An early sign before a stop", "yes" if enough else "partly",
            (f"{stops['stops']} stops on {stops['machines_with_stops']} machines in {link['event']}.{stops['column']}, at most "
             f"{stops['most_on_one_machine']} on one machine; a model starts at {MIN_STOPS} on one machine."
             + ("" if enough else " What the rows support is a comparison a person reads: the readings in the hours before "
                                  "each stop beside the readings at other times.")),
            "the readings, and when each stop began",
            "a comparison per machine, no model" if not enough else "a classifier per machine, tested on stops it has not seen")
    okw = weeks >= A.MIN_WEEKS
    add("L3", "A forecast of the load per machine", "yes" if okw else "no",
        (f"{weeks:g} weeks of operations; a forecast starts at {A.MIN_WEEKS} weeks." if okw else
         f"Too little history: {weeks:g} weeks of operations; a forecast starts at {A.MIN_WEEKS} weeks."),
        "work hours per machine and week, for at least that many weeks",
        f"as in {A.TITLES['forecast']}: a baseline and one regression, tested on the last weeks")
    if customers is None:
        add("L4", "Customers grouped by delay", "no", f"No path of relationships from {link['interval']} to a customer table in the plan.",
            "the links from the operation to the order and from the order to the customer", "none")
    else:
        okc = customers >= A.MIN_CUSTOMERS and ok
        add("L4", "Customers grouped by delay", "yes" if okc else "no",
            (f"{customers} customers with orders (it starts at {A.MIN_CUSTOMERS}) and {orders} orders (it starts at {A.MIN_ORDERS})."),
            "one row per customer: orders, lead time, waiting hours, share of orders through each machine",
            f"as in {A.TITLES['segments']}: k-means with the number of groups chosen by the stated rule")
    return {"analyses": out, "counted": {"orders": orders, "weeks": weeks, "customers": customers, "stops": stops},
            "note": ("Suggestions by fixed rules over counts. Krusgraph drafts no notebook for these four and runs none; "
                     "the thresholds are those of its analysis notebooks.")}
