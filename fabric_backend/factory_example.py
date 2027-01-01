"""The worked example of docs/FACTORY-LEAD-TIME.md, computed (round IOT1): the engine run on the factory sample
(factory_demo), the time link counted and confirmed, the drafted view read on SQLite, and the two figures of the page.

    facts()      every number the page quotes, from one run
    figures()    {"factory-three-systems.svg": ..., "factory-lead-time.svg": ...}

    python -m fabric_backend.factory_example            # print the facts
    python -m fabric_backend.factory_example --write    # write the two figures to docs/img/

Nothing here is read by a tool: it is the page's arithmetic, kept beside the sample so a test can repeat it.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from . import factory_demo as F
from . import time_links as T

SHIFT = F.UTC_OFFSET_MINUTES
ENTRY = {"event": "iot.sensor_reading", "at": "reading_time_utc", "interval": "m3.mo_operation", "from": "started_at",
         "to": "finished_at", "on": ["machine_id", "work_centre"], "shift_minutes": SHIFT}
HOURS_BEFORE = 24


def _h(minutes) -> float:
    return round((minutes or 0) / 60, 1)


@lru_cache(maxsize=1)
def facts() -> dict:
    from . import cross_match as X, evidence, graphs, infer
    s, ex = F.sqlite()
    p = infer.plan(s, execute=ex, profile=True)
    v = evidence.validate(p, ex, max_items=200)
    match = next(c for c in X.count(s, ex)["candidates"] if c["rule"] == "M0")
    judged = X.judge(match, match["counts"])
    other = graphs.suggest(p, ex, check=15)["candidates"]
    link = T.resolve(p, ENTRY)
    cand = T.candidates(p)[0]
    counted = T.count(p, link, ex)
    view = T.view(p, link)
    ex.connection.execute("CREATE TEMP VIEW v AS " + _sqlite(view["sql"].split(" AS\n", 1)[1]))
    one = lambda sql: ex.connection.execute(sql).fetchone()                      # noqa: E731
    naive = one("SELECT COUNT(*), SUM((julianday(o.finished_at) - julianday(o.started_at)) * 24) FROM [m3].[mo_operation] o "
                "JOIN [iot].[sensor_reading] e ON UPPER(REPLACE(e.machine_id, '-', '')) = o.work_centre "
                f"AND datetime(e.reading_time_utc, '{SHIFT} minutes') >= o.started_at "
                f"AND datetime(e.reading_time_utc, '{SHIFT} minutes') < o.finished_at")
    true = one("SELECT COUNT(*), SUM(work_minutes) / 60.0 FROM v")
    lead = one("SELECT COUNT(*), AVG((julianday(h.finished_at) - julianday(h.released_at)) * 24), "
               "AVG(w.work) / 60.0 FROM [m3].[mo_head] h JOIN (SELECT mo_number, SUM(work_minutes) AS work FROM v "
               "GROUP BY mo_number) w ON w.mo_number = h.mo_number")
    by_press = dict(ex.connection.execute(
        "SELECT CASE WHEN h.mo_number IN (SELECT mo_number FROM v WHERE work_centre = ?) THEN 'press' ELSE 'other' END, "
        "AVG((julianday(h.finished_at) - julianday(h.released_at)) * 24) FROM [m3].[mo_head] h GROUP BY 1", (F.PRESS,)).fetchall())
    # the sign: readings on the press in the 24 hours before a stop began, beside its readings at other times
    sign = ex.connection.execute(
        "WITH r AS (SELECT datetime(reading_time_utc, ? || ' minutes') AS at, vibration_mm_s AS vib, temperature_c AS temp, state, "
        "LAG(state) OVER (ORDER BY reading_time_utc) AS was FROM [iot].[sensor_reading] WHERE machine_id = ?), "
        "stops AS (SELECT at FROM r WHERE state = 'stopped' AND (was IS NULL OR was <> 'stopped')) "
        "SELECT EXISTS (SELECT 1 FROM stops s WHERE r.at < s.at AND r.at >= datetime(s.at, ? || ' hours')) AS before, "
        "COUNT(*), AVG(vib), AVG(temp) FROM r WHERE state = 'running' GROUP BY 1 ORDER BY 1",
        (str(SHIFT), F.sensor_id(F.PRESS), str(-HOURS_BEFORE))).fetchall()
    clock = {}
    for shift in (0, SHIFT):
        n, off = one("SELECT COUNT(*), SUM(CASE WHEN e.state <> 'running' THEN 1 ELSE 0 END) FROM [m3].[mo_operation] o "
                     "JOIN [iot].[sensor_reading] e ON UPPER(REPLACE(e.machine_id, '-', '')) = o.work_centre "
                     f"AND datetime(e.reading_time_utc, '{shift} minutes') >= o.started_at "
                     f"AND datetime(e.reading_time_utc, '{shift} minutes') < o.finished_at")
        clock[shift] = {"readings_in_operations": n, "not_running": off, "share_not_running": round(off / n, 3)}
    r = T.reading(p, link, ex)
    a = T.analyses(p, link, ex)
    top = [c["customer"]["CUNO"] for c in r["customers"]["top"]]
    accounts = {str(x[0]).strip().upper(): x[1] for x in ex.connection.execute("SELECT M3_Customer_No__c, Id FROM [sfdc].[Account] "
                                                                                "WHERE M3_Customer_No__c IS NOT NULL")}
    late = dict(ex.connection.execute("SELECT AccountId, COUNT(*) FROM [sfdc].[Case] WHERE Subject = ? GROUP BY 1", (F.LATE_SUBJECT,)))
    late_top = sum(late.get(accounts.get(c), 0) for c in top)
    machines = {m["machine"]: m for m in r["machines"]}
    return {
        "rows": F.counts(), "tables": len(list(p.schema)),
        "keys": {"found": len(p.keys), "summary": v["summary"]}, "links": len(p.relationships),
        "customer_match": {"rule": match["rule"], "column": match["from"]["column"], "filled": match["counts"]["a_filled"],
                           "found": match["counts"]["a_found"], "customers": match["counts"]["b_rows"],
                           "customers_found": match["counts"]["b_found"], "offer": judged["offer"]},
        "other_candidates": [f"{c['source']}.{'+'.join(c['source_cols'])} -> {c['target']}" for c in other],
        "time_link": {"candidate": {"event": cand["event"], "interval": cand["interval"]}, "counts": counted,
                      "joined_as_is_rows": naive[0] + counted["match"]["without_readings"],
                      "work_hours": round(true[1], 1), "work_hours_joined_as_is": round(naive[1], 1),
                      "times_too_much": round(naive[1] / true[1], 1), "view": view["name"], "view_rows": true[0]},
        "clock": clock,
        "lead": {"orders": lead[0], "hours": round(lead[1], 1), "work_hours": round(lead[2], 1),
                 "wait_hours": round(lead[1] - lead[2], 1), "wait_share": round((lead[1] - lead[2]) / lead[1], 2),
                 "through_press": round(by_press["press"], 1), "not_through_press": round(by_press["other"], 1)},
        "machines": r["machines"], "stands_out": r["stands_out"], "totals": r["totals"],
        "press": machines[F.PRESS], "paint": machines[F.PAINT],
        "sign": {"hours_before": HOURS_BEFORE,
                 "before": {"readings": sign[1][1], "vibration": round(sign[1][2], 2), "temperature": round(sign[1][3], 1)},
                 "other": {"readings": sign[0][1], "vibration": round(sign[0][2], 2), "temperature": round(sign[0][3], 1)}},
        "customers": {**r["customers"], "top_numbers": top, "no_account": [c for c in top if c not in accounts],
                      "late_cases": sum(late.values()), "late_cases_top": late_top},
        "options": r["options"], "analyses": a["analyses"], "counted": a["counted"],
    }


def _sqlite(sql: str) -> str:
    from .dialects import sqlite_sql
    return sqlite_sql(F.sqlite_time_sql(sql))


# ------------------------------------------------------------------ the figures --------------------------------------
INK, MUTED, LINE, PAPER = "#1f2a2e", "#5b6b70", "#c9d3d1", "#ffffff"
SAGE, CORAL, SAND = "#7fa68a", "#e0725a", "#f4efe6"
FONT = "font-family=\"system-ui, -apple-system, 'Segoe UI', sans-serif\""


def _svg(w: int, h: int, title: str, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{title}">\n'
            f'<title>{title}</title>\n<rect width="{w}" height="{h}" fill="{PAPER}"/>\n{body}</svg>\n')


def _text(x, y, s, size=15, fill=INK, anchor="start", weight="400") -> str:
    return f'<text x="{x}" y="{y}" {FONT} font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>\n'


def three_systems(f: dict) -> str:
    m, t = f["customer_match"], f["time_link"]["counts"]
    boxes = [(30, "Sensors", ["machine", "sensor_reading"], f"{f['rows']['iot.sensor_reading']:,} readings"),
             (330, "ERP", ["mo_operation", "mo_head", "OOHEAD", "OCUSMA"], f"{f['rows']['m3.mo_operation']:,} operations"),
             (630, "CRM", ["Account", "Case"], f"{f['rows']['sfdc.Account']} accounts")]
    b = ""
    for x, name, tables, count in boxes:
        b += f'<rect x="{x}" y="60" width="240" height="190" rx="12" fill="{SAND}" stroke="{LINE}"/>\n'
        b += _text(x + 20, 92, name, 19, weight="600") + _text(x + 20, 114, count, 13, MUTED)
        for i, tb in enumerate(tables):
            b += f'<rect x="{x + 20}" y="{128 + i * 28}" width="200" height="22" rx="5" fill="{PAPER}" stroke="{LINE}"/>\n'
            b += _text(x + 30, 144 + i * 28, tb, 13)
    b += f'<path d="M270 139 H330" stroke="{CORAL}" stroke-width="3" stroke-dasharray="7 5" fill="none"/>\n'
    b += f'<path d="M570 223 H630 V139" stroke="{SAGE}" stroke-width="3" fill="none"/>\n'
    b += _text(300, 290, "machine and time", 14, INK, "middle", "600")
    b += _text(300, 310, f"no key; {t['machines']['equal_as_written']} of {t['machines']['in_interval_table']} machines written the same,", 13, MUTED, "middle")
    b += _text(300, 328, f"{t['machines']['equal_after_normalising']} of {t['machines']['in_interval_table']} once dashes and case are set aside", 13, MUTED, "middle")
    b += _text(300, 346, "Krusgraph asks; you say yes", 13, CORAL, "middle", "600")
    b += _text(640, 290, "customer number", 14, INK, "middle", "600")
    b += _text(640, 310, f"{m['found']} of {m['filled']} accounts with a number find their customer;", 13, MUTED, "middle")
    b += _text(640, 328, f"{m['customers'] - m['customers_found']} customer has no account", 13, MUTED, "middle")
    b += _text(640, 346, "found and counted; you accept it", 13, SAGE, "middle", "600")
    b += _text(30, 36, "Three systems, and how they meet", 20, weight="600")
    return _svg(900, 370, "Three systems and how they meet: sensors and ERP through machine and time, ERP and CRM through the customer number", b)


def lead_time(f: dict) -> str:
    L = f["lead"]
    scale = 620 / L["hours"]
    w_work, w_wait = L["work_hours"] * scale, L["wait_hours"] * scale
    b = _text(30, 36, "Lead time of a manufacturing order, on average", 20, weight="600")
    b += f'<rect x="30" y="60" width="{w_work:.0f}" height="46" rx="6" fill="{SAGE}"/>\n'
    b += f'<rect x="{30 + w_work:.0f}" y="60" width="{w_wait:.0f}" height="46" rx="6" fill="{CORAL}"/>\n'
    b += _text(42, 89, f"work {L['work_hours']} h", 15, PAPER, weight="600")
    b += _text(42 + w_work, 89, f"waiting {L['wait_hours']} h", 15, PAPER, weight="600")
    b += _text(670, 89, f"{L['hours']} h", 15, INK, weight="600")
    b += _text(30, 150, "Waiting in front of each work centre, share of all waiting between operations", 15, weight="600")
    names = {r[1]: r[2] for r in F.tables()["m3"]["work_centre"][2]}
    for i, m in enumerate(f["machines"]):
        y = 172 + i * 34
        w = max(2, m["share_of_waiting"] * 520)
        stands = f["stands_out"] and m["machine"] == f["stands_out"]["machine"]
        b += _text(30, y + 17, f"{m['machine']} {names[m['machine']]}", 14)
        b += f'<rect x="150" y="{y}" width="{w:.0f}" height="24" rx="5" fill="{CORAL if stands else LINE}"/>\n'
        b += _text(158 + w, y + 17, f"{m['share_of_waiting'] * 100:.0f} %   ({m['work_hours_per_operation']} h work, "
                                    f"{m['wait_hours_per_operation']} h waiting per operation)", 13, MUTED)
    return _svg(900, 172 + len(f["machines"]) * 34 + 16, "Lead time split into work and waiting, and the waiting per work centre", b)


def figures() -> dict[str, str]:
    f = facts()
    return {"factory-three-systems.svg": three_systems(f), "factory-lead-time.svg": lead_time(f)}


def main(argv: list[str] | None = None) -> None:
    import sys
    argv = sys.argv[1:] if argv is None else argv
    if "--write" in argv:
        img = Path(__file__).resolve().parents[1] / "docs" / "img"
        for name, svg in figures().items():
            (img / name).write_text(svg, encoding="utf-8")
            print("wrote", img / name)
    else:
        print(json.dumps(facts(), indent=1, default=str))


if __name__ == "__main__":
    main()
