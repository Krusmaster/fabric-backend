"""An invented factory in three systems: machine sensors, an ERP with Infor M3's order tables, and a CRM with
Salesforce's object names (round IOT1, 1 January 2027).

The question the sample is made for: "What drives our lead time?" Eight weeks (2 November to 27 December 2026), one
factory with six work centres, about 300 customer orders and one manufacturing order per order line.

| Schema | What | Tables |
|---|---|---|
| iot | sensor readings, one row per machine every 15 minutes, in a lakehouse table | machine, sensor_reading |
| m3 | customers, items, orders and order lines with Infor M3's names; manufacturing with plain names | OCUSMA, MITMAS, OOHEAD, OOLINE, work_centre, mo_head, mo_operation |
| sfdc | accounts and cases with Salesforce's object and field names | Account, Case |

Where the names come from. `OCUSMA`, `MITMAS`, `OOHEAD`, `OOLINE` and their columns are the example names of
docs/MULTI-SYSTEM-DEMO.md and docs/systems/INFOR-M3.md. `Account`, `Case` and their fields are those of the Salesforce
pack (fabric_backend/packs/salesforce). The manufacturing tables (`work_centre`, `mo_head`, `mo_operation`) and the
sensor tables have PLAIN INVENTED NAMES: no source with M3's manufacturing field names was read for this round, so no M3
name is used for them. Every row is made up: customers are "Alpha Tools AB", "Bravo Freight AB" and so on. Infor M3 and
Salesforce are trademarks of their owners; Krusgraph is independent and not affiliated with them.

The story, planted as rows (planted() finds each one in the rows; tests/test_iot1_factory.py checks them):
  - the press (work centre WC02) stops five times, and its vibration rises during the two days before each stop;
    its temperature does not;
  - operations queue in front of the press during and after a stop, so the manufacturing orders that pass the press
    wait longer;
  - five customers buy mostly pressed items, so they carry most of the waiting; they also open most of the
    "Where is my order?" cases in the CRM.

The traps:
  - a sensor reading belongs to an operation through the machine AND the time between start and finish: no key joins
    them, and a join gives many readings per operation, so an operation's hours are repeated;
  - the sensor clock is UTC (`reading_time_utc`), the ERP's times are local (UTC+1 in the whole period);
  - the machine is `WC02` in the ERP and `wc-02` in the sensor system;
  - one customer with orders has no account in the CRM, and it is one of the five;
  - the cause people believe in: the paint shop (WC04) has the longest work per operation, yet almost nothing waits
    in front of it;
  - the welding sensor is silent for a day and a half, so some operations have no reading.

Deterministic: GENERATOR is plain Python on `random.Random(seed)` using only `random()`; the same text is the code cell
of the Fabric notebook, so what the tests count is what the notebook writes.

    tables(seed=7)          -> {schema: {table: (columns, types, rows)}}
    planted(seed=7)         -> what is planted, found in the rows
    sqlite(seed=7)          -> (Schema, execute): the three schemas on one SQLite connection, tables keyed schema.table
    notebook_cells(...)     -> the Fabric notebook: DRY_RUN = True by default; writes only the three schemas
    notebook_ipynb(...)     -> the same as .ipynb

    python -m fabric_backend.factory_demo --ipynb factory_demo.ipynb
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import notebook as _nb

SEED = 7
SCHEMAS = ("iot", "m3", "sfdc")
SCHEMA = "+".join(SCHEMAS)
REFUSED_SCHEMAS = ("dbo", "silver", "gold", "krusgraph", "krusgraph_analysis")
OWNER_MARK = "krusgraph.demo"
OWNER = "factory_demo"
TRADEMARKS = ("Infor M3 and Salesforce are trademarks of their owners; Krusgraph is independent and not affiliated "
              "with them.")

GENERATOR = r'''
import math
import random
from datetime import datetime, timedelta
from decimal import Decimal

D, B, T = "decimal(15,2)", "bigint", "datetime2"
START = datetime(2026, 11, 2)                    # a Monday, local time; the whole period is UTC+1
DAYS = 56
UTC_OFFSET_MINUTES = 60                          # local = UTC + 60 minutes
STEP_MINUTES = 15
CONO = 100
NATO = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliett", "Kilo", "Lima",
        "Mike", "November", "Oscar", "Papa", "Quebec", "Romeo", "Sierra", "Tango"]
TRADE = ["Tools AB", "Freight AB"]
# work centre: (name, how many operations it runs at once, shortest and longest hours of work per operation)
CENTRES = {"WC01": ("Saw", 1, 0.2, 0.7), "WC02": ("Press", 1, 1.4, 2.6), "WC03": ("Weld", 1, 0.3, 0.9),
           "WC04": ("Paint", 5, 3.0, 5.0), "WC05": ("Assembly", 3, 2.0, 3.6), "WC06": ("Test", 1, 0.4, 0.9)}
PRESS, PAINT, WELD = "WC02", "WC04", "WC03"
# planted: the press stops five times (day, hour, hours it stands); the others stop briefly, with no sign before
PRESS_STOPS = [(8, 6, 30), (17, 14, 38), (27, 3, 26), (37, 10, 34), (46, 19, 28)]
SHORT_STOPS = {"WC01": [(12, 9, 2), (33, 15, 1)], "WC03": [(21, 11, 2), (44, 8, 2)], "WC04": [(30, 13, 1)],
               "WC05": [(15, 10, 2)], "WC06": [(25, 16, 1), (41, 9, 2)]}
RISE_HOURS = 48                                  # the press's vibration rises during this long before a stop
SILENT = (WELD, 19, 12, 36)                      # planted: the welding sensor sends nothing from day 19, 12:00, for 36 hours
PRESSED_BUYERS = (3, 7, 12, 18, 26)              # planted: these customers buy mostly pressed items
NO_ACCOUNT = 18                                  # planted: this customer has no account in the CRM
N_CUSTOMERS, N_ORDERS = 40, 300
LATE_SUBJECT = "Where is my order?"
COLUMNS = {
    "iot": {"machine": ["machine_id", "machine_name", "hall"],
            "sensor_reading": ["reading_id", "machine_id", "reading_time_utc", "vibration_mm_s", "temperature_c", "state"]},
    "m3": {"OCUSMA": ["CONO", "CUNO", "CUNM", "CSCD"],
           "MITMAS": ["CONO", "ITNO", "ITDS", "ITGR"],
           "OOHEAD": ["CONO", "ORNO", "CUNO", "ORDT"],
           "OOLINE": ["CONO", "ORNO", "PONR", "ITNO", "ORQT", "LNAM"],
           "work_centre": ["CONO", "work_centre", "work_centre_name"],
           "mo_head": ["CONO", "mo_number", "ITNO", "ORNO", "PONR", "released_at", "finished_at"],
           "mo_operation": ["CONO", "mo_number", "sequence_no", "work_centre", "started_at", "finished_at"]},
    "sfdc": {"Account": ["Id", "Name", "AccountNumber", "M3_Customer_No__c"],
             "Case": ["Id", "CaseNumber", "AccountId", "Subject", "CreatedDate"]},
}
TYPES = {"sensor_reading": {"reading_id": B, "reading_time_utc": T, "vibration_mm_s": D, "temperature_c": D},
         "OCUSMA": {"CONO": B}, "MITMAS": {"CONO": B}, "OOHEAD": {"CONO": B, "ORDT": B},
         "OOLINE": {"CONO": B, "PONR": B, "ORQT": D, "LNAM": D}, "work_centre": {"CONO": B},
         "mo_head": {"CONO": B, "PONR": B, "released_at": T, "finished_at": T},
         "mo_operation": {"CONO": B, "sequence_no": B, "started_at": T, "finished_at": T},
         "Case": {"CreatedDate": T}}


def generate(seed=7):
    """{schema: {table: (columns, types, rows)}}: the same rows for the same seed, everywhere."""
    rng = random.Random(seed)
    r = rng.random

    def pick(n):
        return min(int(r() * n), n - 1)

    def normal():
        return math.sqrt(-2.0 * math.log(1.0 - r())) * math.cos(2.0 * math.pi * r())

    def stamp(hours):                             # hours since START, to a whole minute, as local time
        return (START + timedelta(minutes=round(hours * 60))).strftime("%Y-%m-%d %H:%M:%S")

    def sf_id(prefix, n):
        return f"{prefix}{n:015d}"[:18].ljust(18, "A")

    rows = {s: {t: [] for t in ts} for s, ts in COLUMNS.items()}
    m3, iot, sf = rows["m3"], rows["iot"], rows["sfdc"]

    # ---- customers, in the ERP and in the CRM ------------------------------------------------------------------
    for i in range(1, N_CUSTOMERS + 1):
        name = f"{NATO[(i - 1) % 20]} {TRADE[(i - 1) // 20]}"
        cuno = f"C{i:04d}"
        m3["OCUSMA"].append((CONO, cuno, name, "SE"))
        if i != NO_ACCOUNT:                       # typed the way people type it: lower case, a stray space
            typed = cuno.lower() if i % 6 == 0 else cuno + " " if i % 7 == 0 else cuno
            sf["Account"].append((sf_id("001", i), name, f"ACC-{1000 + i}", typed))
    for k in range(1, 7):                         # accounts that are not customers yet: no ERP number
        sf["Account"].append((sf_id("001", 900 + k), f"Prospect {k} AB", f"ACC-{1900 + k}", None))

    # ---- items: the first ten are pressed ----------------------------------------------------------------------
    items = []
    for i in range(1, 25):
        pressed = i <= 10
        itno = f"{'P' if pressed else 'N'}-{i:03d}"
        items.append((itno, pressed))
        m3["MITMAS"].append((CONO, itno, f"Demo item {i:03d}", "PRESSED" if pressed else "PLAIN"))
    for wc, (name, _, _, _) in CENTRES.items():
        m3["work_centre"].append((CONO, wc, name))
        iot["machine"].append((wc.lower()[:2] + "-" + wc[2:], name, "Hall 1"))

    # ---- orders and lines; one manufacturing order per line ----------------------------------------------------
    horizon = (DAYS - 5) * 24.0                   # the last orders still have time to finish
    jobs, mo_n = [], 0
    arrivals = sorted(r() * horizon for _ in range(N_ORDERS))
    for o, at in enumerate(arrivals, 1):
        c = 1 + pick(N_CUSTOMERS)
        if r() < 0.3:                             # the five order more often than the others
            c = PRESSED_BUYERS[pick(len(PRESSED_BUYERS))]
        orno = f"{5000 + o:07d}"
        day = START + timedelta(hours=at)
        m3["OOHEAD"].append((CONO, orno, f"C{c:04d}", int(day.strftime("%Y%m%d"))))
        for ponr in range(1, 2 + pick(3)):
            likes_pressed = 0.95 if c in PRESSED_BUYERS else 0.12
            pool = [it for it in items if it[1] == (r() < likes_pressed)]
            itno, pressed = pool[pick(len(pool))]
            qty = 5 * (1 + pick(12))
            m3["OOLINE"].append((CONO, orno, ponr * 10, itno, Decimal(qty), Decimal(qty * (180 + 20 * pick(9)))))
            mo_n += 1
            jobs.append({"mo": f"{700000 + mo_n}", "itno": itno, "orno": orno, "ponr": ponr * 10, "c": c, "pressed": pressed,
                         "release": at + 1.0 + 3.0 * r(), "ops": []})

    # ---- the stops, in hours since START -----------------------------------------------------------------------
    stops = {wc: [] for wc in CENTRES}
    for d, h, n in PRESS_STOPS:
        stops[PRESS].append((d * 24.0 + h, d * 24.0 + h + n))
    for wc, ss in SHORT_STOPS.items():
        for d, h, n in ss:
            stops[wc].append((d * 24.0 + h, d * 24.0 + h + n))

    def after_stops(wc, t, dur):                  # the first moment at or after t when dur hours fit before a stop
        for a, b in stops[wc]:
            if t < b and t + dur > a:
                t = b
        return t

    # ---- the factory: each work centre takes the operation that arrived first ----------------------------------
    free = {wc: [0.0] * CENTRES[wc][1] for wc in CENTRES}
    route = lambda j: ["WC01"] + ([PRESS] if j["pressed"] else []) + ["WC03", "WC04", "WC05", "WC06"]
    for j in jobs:
        j["route"], j["ready"], j["step"] = route(j), j["release"], 0
        j["dur"] = [CENTRES[wc][2] + (CENTRES[wc][3] - CENTRES[wc][2]) * r() for wc in j["route"]]
    waiting = list(jobs)
    while waiting:
        j = min(waiting, key=lambda x: (x["ready"], x["mo"]))
        wc, dur = j["route"][j["step"]], j["dur"][j["step"]]
        k = min(range(len(free[wc])), key=lambda i: free[wc][i])
        start = after_stops(wc, max(j["ready"], free[wc][k]), dur)
        end = start + dur
        free[wc][k] = end
        j["ops"].append((wc, start, end))
        j["ready"], j["step"] = end + 0.02 + 0.06 * r(), j["step"] + 1    # a short move to the next work centre
        if j["step"] == len(j["route"]):
            waiting.remove(j)
    for j in jobs:
        done = j["ops"][-1][2]
        m3["mo_head"].append((CONO, j["mo"], j["itno"], j["orno"], j["ponr"], stamp(j["release"]), stamp(done)))
        for n, (wc, a, b) in enumerate(j["ops"], 1):
            m3["mo_operation"].append((CONO, j["mo"], n * 10, wc, stamp(a), stamp(b)))

    # ---- sensor readings: every 15 minutes per machine, in UTC -------------------------------------------------
    steps = DAYS * 24 * 60 // STEP_MINUTES
    per_hour = 60 // STEP_MINUTES
    runs = {wc: [False] * steps for wc in CENTRES}
    for j in jobs:
        for wc, a, b in j["ops"]:
            for step in range(max(0, math.ceil(a * per_hour)), min(steps, math.ceil(b * per_hour))):
                runs[wc][step] = True
    rid = 0
    silent = (SILENT[1] * 24.0 + SILENT[2], SILENT[1] * 24.0 + SILENT[2] + SILENT[3])
    for wc in CENTRES:
        machine = wc.lower()[:2] + "-" + wc[2:]
        for step in range(steps):
            t = step * STEP_MINUTES / 60.0
            stopped = any(a <= t < b for a, b in stops[wc])
            running = runs[wc][step] and not stopped
            noise_v, noise_t = normal(), normal()
            if wc == SILENT[0] and silent[0] <= t < silent[1]:
                continue
            base = 2.0 + 0.1 * list(CENTRES).index(wc)
            rise = 0.0
            if wc == PRESS:
                for a, _ in stops[wc]:
                    if a - RISE_HOURS <= t < a:
                        rise = 3.6 * (t - (a - RISE_HOURS)) / RISE_HOURS
            vib = (base + rise + 0.18 * noise_v) if running else (0.15 + 0.03 * abs(noise_v))
            temp = (46.0 if running else 31.0) + 2.0 * math.sin(2 * math.pi * (t % 24) / 24) + 0.8 * noise_t
            rid += 1
            utc = (START + timedelta(minutes=step * STEP_MINUTES - UTC_OFFSET_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
            iot["sensor_reading"].append((rid, machine, utc, Decimal(f"{max(vib, 0.0):.2f}"), Decimal(f"{temp:.2f}"),
                                          "stopped" if stopped else "running" if running else "idle"))

    # ---- cases in the CRM: "Where is my order?" follows the waiting; the other subjects do not ------------------
    wait_of = {}
    for j in jobs:
        work = sum(b - a for _, a, b in j["ops"])
        wait_of.setdefault(j["c"], []).append((j["ops"][-1][2], j["ops"][-1][2] - j["release"] - work))
    account = {int(a[3].strip()[1:]): a[0] for a in sf["Account"] if a[3]}
    case_n = 0
    for c in sorted(wait_of):
        if c not in account:
            continue
        for done, wait in wait_of[c]:
            if wait > 18.0 and r() < 0.6:
                case_n += 1
                sf["Case"].append((sf_id("500", case_n), f"{case_n:08d}", account[c], LATE_SUBJECT, stamp(done - 2.0 - 6.0 * r())))
        for _ in range(pick(3)):
            case_n += 1
            sf["Case"].append((sf_id("500", case_n), f"{case_n:08d}", account[c],
                               ("Invoice question", "Product question")[pick(2)], stamp(r() * horizon)))
    out = {}
    for s, ts in COLUMNS.items():
        out[s] = {t: (cols, [TYPES.get(t, {}).get(c, "string") for c in cols], rows[s][t]) for t, cols in ts.items()}
    return out
'''

_NS: dict = {}
exec(compile(GENERATOR, "<factory_demo generator>", "exec"), _NS)
COLUMNS = _NS["COLUMNS"]
PRESS, PAINT, WELD = _NS["PRESS"], _NS["PAINT"], _NS["WELD"]
UTC_OFFSET_MINUTES = _NS["UTC_OFFSET_MINUTES"]
LATE_SUBJECT = _NS["LATE_SUBJECT"]
NO_ACCOUNT = f"C{_NS['NO_ACCOUNT']:04d}"
PRESSED_BUYERS = tuple(f"C{i:04d}" for i in _NS["PRESSED_BUYERS"])


def sensor_id(work_centre: str) -> str:
    """How the sensor system writes a work centre: WC02 is wc-02."""
    return work_centre.lower()[:2] + "-" + work_centre[2:]


def tables(seed: int = SEED) -> dict[str, dict[str, tuple[list[str], list[str], list[tuple]]]]:
    """{schema: {table: (columns, types, rows)}}; decimals as Decimal, times as 'YYYY-MM-DD HH:MM:SS' text."""
    return _NS["generate"](seed)


def counts(seed: int = SEED) -> dict[str, int]:
    return {f"{s}.{t}": len(v[2]) for s, ts in tables(seed).items() for t, v in ts.items()}


def planted(seed: int = SEED) -> dict:
    """What GENERATOR plants, found in its own rows (so a changed seed still says where)."""
    t = tables(seed)
    ops, heads = t["m3"]["mo_operation"][2], t["m3"]["mo_head"][2]
    readings = t["iot"]["sensor_reading"][2]
    per_op = {}
    by_machine: dict[str, int] = {}
    for row in readings:
        by_machine[row[1]] = by_machine.get(row[1], 0) + 1
    accounts = {a[3].strip().upper() for a in t["sfdc"]["Account"][2] if a[3]}
    erp = {c[1] for c in t["m3"]["OCUSMA"][2]}
    with_orders = {o[2] for o in t["m3"]["OOHEAD"][2]}
    for o in ops:
        per_op[o[3]] = per_op.get(o[3], 0) + 1
    return {
        "press": PRESS, "press_stops": len(_NS["PRESS_STOPS"]), "rise_hours": _NS["RISE_HOURS"],
        "believed_cause": PAINT,
        "machine_written": {"erp": PRESS, "sensors": sensor_id(PRESS),
                            "equal_as_written": len({m[0] for m in t["iot"]["machine"][2]} & {w[1] for w in t["m3"]["work_centre"][2]})},
        "clocks": {"sensors": "UTC", "erp": "local", "minutes": UTC_OFFSET_MINUTES},
        "no_account": {"customer": NO_ACCOUNT, "has_orders": NO_ACCOUNT in with_orders,
                       "customers_without_account": sorted(c for c in erp if c not in accounts)},
        "pressed_buyers": list(PRESSED_BUYERS),
        "silent_sensor": {"machine": sensor_id(WELD), "hours": _NS["SILENT"][3]},
        "rows": {"readings": len(readings), "operations": len(ops), "manufacturing_orders": len(heads),
                 "operations_per_work_centre": dict(sorted(per_op.items())), "readings_per_machine": dict(sorted(by_machine.items()))},
    }


def _kind(k: str) -> str:
    return "decimal" if k.startswith("decimal") else "bigint" if k == "bigint" else "datetime2" if k == "datetime2" else "nvarchar"


_FUNC = re.compile(r"\b(DATEDIFF|DATEADD)\s*\(\s*MINUTE\s*,", re.I)


def _split(sql: str, start: int) -> tuple[list[str], int]:
    """The comma-separated arguments from `start` to the closing parenthesis of the call, and where it ends."""
    depth, args, last = 0, [], start
    for i in range(start, len(sql)):
        ch = sql[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                args.append(sql[last:i])
                return args, i + 1
            depth -= 1
        elif ch == "," and depth == 0:
            args.append(sql[last:i])
            last = i + 1
    raise ValueError("unbalanced parentheses in a time function")


def sqlite_time_sql(sql: str) -> str:
    """The two T-SQL time functions the drafted view uses, for SQLite: DATEDIFF(MINUTE, a, b) as whole minutes from
    julianday, DATEADD(MINUTE, n, x) as datetime(x, n minutes). Nothing else is rewritten."""
    while (m := _FUNC.search(sql)) is not None:
        args, end = _split(sql, m.end())
        a, b = (x.strip() for x in args)
        if m.group(1).upper() == "DATEDIFF":
            new = f"CAST(ROUND((julianday({b}) - julianday({a})) * 1440) AS INTEGER)"
        else:
            new = f"datetime({b}, ({a}) || ' minutes')"
        sql = sql[:m.start()] + new + sql[end:]
    return sql


def sqlite(seed: int = SEED, data: dict | None = None):
    """(Schema, execute): the three schemas ATTACHed on one in-memory SQLite connection, tables keyed `schema.table` as a
    read of several schemas gives them. Times are text ('YYYY-MM-DD HH:MM:SS'), typed datetime2 in the Schema. T-SQL's
    DATEDIFF and DATEADD by the minute are rewritten (sqlite_time_sql), so the drafted view runs as written. One index
    per time table on its machine column keeps the counting short."""
    import sqlite3

    from .dialects import sqlite_sql
    from .multi_schema import combine
    from .multi_system_demo import _charindex, _patindex
    from .schema import Schema
    con = sqlite3.connect(":memory:")
    con.create_function("PATINDEX", 2, _patindex, deterministic=True)
    con.create_function("CHARINDEX", 2, _charindex, deterministic=True)
    schemas = []
    for schema, ts in (data if data is not None else tables(seed)).items():
        con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
        info = []
        for name, (cols, kinds, rows) in ts.items():
            con.execute(f"CREATE TABLE [{schema}].[{name}] ({', '.join(f'[{c}]' for c in cols)})")
            con.executemany(f"INSERT INTO [{schema}].[{name}] VALUES ({','.join('?' * len(cols))})",
                            [tuple(float(v) if k.startswith("decimal") and v is not None else v for v, k in zip(r, kinds))
                             for r in rows])
            info += [(schema, name, c, _kind(k), i) for i, (c, k) in enumerate(zip(cols, kinds), 1)]
        schemas.append(Schema.from_information_schema(info, schema=schema))
        if "sensor_reading" in ts:
            con.execute(f"CREATE INDEX [{schema}].[ix_sensor_reading] ON [sensor_reading] ([machine_id], [reading_time_utc])")

    def execute(sql: str):
        cur = con.execute(sqlite_sql(sqlite_time_sql(sql)))
        names = [d[0] for d in cur.description or []]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    execute.connection = con
    return (combine(schemas) if len(schemas) > 1 else schemas[0]), execute


# ------------------------------------------------------------------ the Fabric notebook --------------------------------

def notebook_cells(seed: int = SEED) -> list[tuple[str, str]]:
    """A markdown cell, the parameters (DRY_RUN = True: generate and count, write nothing), the generator (GENERATOR
    verbatim) and the write cell. It writes only the three schemas, refuses dbo and the silver and gold schemas, and
    replaces a table only when this notebook wrote it (table property krusgraph.demo)."""
    intro = ("# Krusgraph factory sample (three systems, one lakehouse)\n\n"
             "Every row is made up. Generated by `fabric_backend/factory_demo.py` (round IOT1). Three schemas: `iot` "
             "(sensor readings per machine), `m3` (customers, orders and manufacturing orders with operations) and "
             "`sfdc` (accounts and cases). The sample is made for one question: what drives the lead time?\n\n"
             "Then pick this lakehouse and the schemas iot, m3 and sfdc in your Krusgraph item.\n\n"
             "**DRY_RUN = True** (the default) generates the rows and prints the counts; nothing is written. Set "
             "DRY_RUN = False to write Delta tables in the three schemas only. dbo and the silver and gold schemas are "
             "refused, and a table this notebook did not write is never replaced.\n\n" + TRADEMARKS)
    params = (f"DRY_RUN = True                 # True: generate and count only; False: write the tables\n"
              f"SCHEMAS = {json.dumps(list(SCHEMAS))}   # one schema per system; never dbo, silver or gold\n"
              f"SEED = {int(seed)}                      # the same seed gives the same rows")
    write = f'''# Write the tables (only when DRY_RUN is False), each as a Delta table in its system's schema.
from pyspark.sql.types import DecimalType, LongType, StringType, StructField, StructType, TimestampType

REFUSED = {json.dumps(list(REFUSED_SCHEMAS))}
OWNER = "{OWNER}"
data = generate(SEED)
bad = [s for s in data if s.lower() in REFUSED or s not in SCHEMAS]
if bad:
    raise ValueError(f"schemas {{bad}} are refused. Nothing was written.")
for schema, ts in data.items():
    for name, (cols, kinds, rows) in ts.items():
        print(f"{{schema}}.{{name:16}} {{len(rows):6}} rows")


def q(*parts):
    return ".".join("`" + p.replace("`", "``") + "`" for p in parts)


def ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("{OWNER_MARK}") == OWNER


def spark_type(k):
    return (DecimalType(15, 2) if k.startswith("decimal") else LongType() if k == "bigint"
            else TimestampType() if k == "datetime2" else StringType())


def value(v, k):
    return datetime.strptime(v, "%Y-%m-%d %H:%M:%S") if k == "datetime2" and v is not None else v


if DRY_RUN:
    print("DRY_RUN = True: nothing was written. Set DRY_RUN = False to write the tables in", ", ".join(data))
else:
    targets = {{(s, n): q(s, n) for s, ts in data.items() for n in ts}}
    foreign = [t for t in targets.values() if not ours_or_absent(t)]
    if foreign:
        raise ValueError("these tables exist and were not written by this notebook: " + ", ".join(foreign) + ". Nothing was written.")
    for schema, ts in data.items():
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(schema)}}")
        for name, (cols, kinds, rows) in ts.items():
            st = StructType([StructField(c, spark_type(k), True) for c, k in zip(cols, kinds)])
            df = spark.createDataFrame([tuple(value(v, k) for v, k in zip(r, kinds)) for r in rows], st)
            df.write.mode("overwrite").format("delta").option("overwriteSchema", "true").saveAsTable(targets[(schema, name)])
            spark.sql(f"ALTER TABLE {{targets[(schema, name)]}} SET TBLPROPERTIES ('{OWNER_MARK}' = '{{OWNER}}')")
            print(targets[(schema, name)], spark.read.table(targets[(schema, name)]).count(), "rows written")'''
    return [("markdown", intro), ("parameters", params),
            ("code", "# The generator (fabric_backend/factory_demo.py, GENERATOR).\n" + GENERATOR), ("code", write)]


def notebook_source(seed: int = SEED, workspace_id: str = "", lakehouse_id: str = "", lakehouse_name: str = "") -> str:
    """notebook-content.py (fabricGitSource); with a lakehouse id, attached to it as the default lakehouse."""
    return _nb.fabric_source(notebook_cells(seed), _nb.notebook_metadata(workspace_id, lakehouse_id, lakehouse_name))


def notebook_ipynb(seed: int = SEED) -> dict:
    from .sap_demo36 import ipynb
    return ipynb(notebook_cells(seed))


def main(argv: list[str] | None = None) -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m fabric_backend.factory_demo", description=__doc__.splitlines()[0])
    ap.add_argument("--ipynb", help="write the Fabric notebook as .ipynb (Import notebook in Fabric)")
    ap.add_argument("--source", help="write the notebook as notebook-content.py (fabricGitSource)")
    a = ap.parse_args(argv)
    if a.ipynb:
        Path(a.ipynb).write_text(json.dumps(notebook_ipynb(), indent=1) + "\n", encoding="utf-8")
    if a.source:
        Path(a.source).write_text(notebook_source(), encoding="utf-8")
    if not (a.ipynb or a.source):
        for k, n in counts().items():
            print(f"{k:24} {n:6}")


if __name__ == "__main__":
    main()
