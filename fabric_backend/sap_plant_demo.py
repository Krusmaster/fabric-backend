"""Two small synthetic samples for the production and maintenance modules of the SAP pack, not SAP data (round SAPPLANT1,
2 January 2027).

    python -m fabric_backend.sap_plant_demo                   # what the engine finds on each sample, as JSON
    python -m fabric_backend.sap_plant_demo maintenance       # one of production_orders, maintenance

Every value is made up: plant 1000, customers Alpha AB and Bravo AB, three machines. No row comes from an SAP system, an
SAP customer or SAP's own demo data. The table and column names are the ones the module files name with their public
sources (sap_module_data/production.json, maintenance.json); the rows are written from the pack, so a run on them shows
that the engine reads tables of this shape and what the checks say, never that the pack is right about SAP. The day the
numbers are asked on is fixed: TODAY and NOW below.

**production_orders**. Six orders in AUFK, of which four are production or process orders; eight operations; eleven
confirmations. What is planted:
- AUFK holds a maintenance order and an internal order beside the four (AUTYP 30 and 01);
- order 1000001 (100 pieces for Alpha AB, basic finish 15 December) is late: nothing is received, and its third
  operation has no actual finish and a scheduled finish of 14 December;
- its second operation was confirmed as 50, 30 and a final 20; the final one was cancelled and entered again as 18
  yield and 2 scrap. AFRU holds five rows for it: summed plainly the yield is 138, without the cancelled row and the
  row that cancels it 98, which is what AFVV holds. Adding AFVV's total to AFRU's rows gives 196;
- the maintenance order's operation is open and past its date too: late operations are 2 without the order category
  and 1 with it;
- operation quantities are in three units (ST, KAR, KG);
- order 1000003 finished, four days after its scheduled finish: late, but nobody waits for it.

**maintenance**. Three machines, eight notifications (seven of maintenance, one of quality), two maintenance orders,
and the three production orders that ran on the machines. What is planted:
- notification 10000004 is a breakdown without an end: the press has stood since 17 December 08:00;
- notification 10000005 is the stop of 10000001 reported once more (same equipment, same start);
- notification 10000002 gives its duration in minutes (90 MIN), the others in hours;
- notification 10000003 runs across midnight: by the dates alone it is a day, by date and time three hours;
- notification 10000006 (the saw) has a start and an end but no breakdown indicator;
- the paint robot moved on 1 December: two time segments in EQUZ, so a join without a date counts its stop twice;
- notification 10000008 is a quality notification in the same table.

No key leads from a machine's stop to the production orders it held up: a notification names equipment, an operation
names a work centre. The sample therefore carries two prepared tables with one timestamp per date and time pair and the
plant's own name of the machine, stop_events and operation_times, and time_link() shows what the existing link through
a machine and a time (time_links.py, KRUSGRAPH_TIME_LINKS) counts on them. That the equipment and the work centre are
the same machine is the plant's own list in this sample, not a key of SAP's.
"""
from __future__ import annotations

import json
import os
from datetime import date

from .sap_modules_demo import _t

LABEL = "synthetic, shaped like SAP tables, not SAP data"
SAMPLES = ("production_orders", "maintenance")
TODAY = "2026-12-18"                                  # the day lateness is asked on
NOW = "2026-12-18 08:00:00"                           # the moment an open breakdown is measured to
_Q = "DECIMAL(13,3)"
_M1, _M2 = "000000000000000001", "000000000000000002"
_O1, _O2, _O3, _O4, _MO1, _MO2, _IO = "000001000001", "000001000002", "000001000003", "000001000004", "000004000001", "000004000002", "000000600001"
_PRESS, _SAW, _PAINT = "000000000010000001", "000000000010000002", "000000000010000003"


def _shared() -> dict:
    return {
        "T001W": _t("MANDT STRING; WERKS STRING; NAME1 STRING", [("100", "1000", "Demo Plant 1000")]),
        "KNA1": _t("MANDT STRING; KUNNR STRING; NAME1 STRING", [("100", "0000000101", "Alpha AB"), ("100", "0000000102", "Bravo AB")]),
        "VBAK": _t("MANDT STRING; VBELN STRING; KUNNR STRING", [("100", "0000000501", "0000000101"), ("100", "0000000502", "0000000102")]),
        "VBAP": _t("MANDT STRING; VBELN STRING; POSNR STRING; MATNR STRING", [("100", "0000000501", "000010", _M1), ("100", "0000000502", "000010", _M1)]),
        "MARA": _t("MANDT STRING; MATNR STRING; MEINS STRING", [("100", _M1, "ST"), ("100", _M2, "KG")]),
    }


def _orders(more: list[tuple]) -> tuple:
    return _t("MANDT STRING; AUFNR STRING; AUTYP STRING; AUART STRING; WERKS STRING; KDAUF STRING; KDPOS STRING", [
        ("100", _O1, "10", "PP01", "1000", "0000000501", "000010"),
        ("100", _O2, "10", "PP01", "1000", "0000000502", "000010"),
        ("100", _O3, "10", "PP01", "1000", "", "000000"), *more])


def _production_orders() -> dict:
    d = date
    return {
        **_shared(),
        "AUFK": _orders([("100", _O4, "40", "PI01", "1000", "", "000000"),
                         ("100", _MO1, "30", "PM01", "1000", "", "000000"),              # a maintenance order
                         ("100", _IO, "01", "0100", "", "", "000000")]),                  # an internal order: no plant, no AFKO row
        "AFKO": _t("MANDT STRING; AUFNR STRING; AUFPL STRING; GSTRP DATE; GLTRP DATE; GLTRS DATE; GETRI DATE", [
            ("100", _O1, "0000000011", d(2026, 12, 8), d(2026, 12, 15), d(2026, 12, 14), None),
            ("100", _O2, "0000000012", d(2026, 12, 14), d(2026, 12, 22), d(2026, 12, 21), None),
            ("100", _O3, "0000000013", d(2026, 12, 7), d(2026, 12, 12), d(2026, 12, 12), d(2026, 12, 16)),
            ("100", _O4, "0000000014", d(2026, 12, 9), d(2026, 12, 11), d(2026, 12, 11), d(2026, 12, 11)),
            ("100", _MO1, "0000000015", d(2026, 12, 9), d(2026, 12, 10), d(2026, 12, 10), None)]),
        "AFPO": _t(f"MANDT STRING; AUFNR STRING; POSNR STRING; MATNR STRING; WERKS STRING; PSMNG {_Q}; WEMNG {_Q}; MEINS STRING", [
            ("100", _O1, "0001", _M1, "1000", 100.0, 0.0, "ST"), ("100", _O2, "0001", _M1, "1000", 40.0, 0.0, "ST"),
            ("100", _O3, "0001", _M1, "1000", 60.0, 60.0, "ST"), ("100", _O4, "0001", _M2, "1000", 500.0, 500.0, "KG")]),
        "CRHD": _t("MANDT STRING; OBJTY STRING; OBJID STRING; ARBPL STRING; WERKS STRING", [
            ("100", "A", "10000001", "SAW-01", "1000"), ("100", "A", "10000002", "PRESS-01", "1000"), ("100", "A", "10000003", "PAINT-01", "1000"),
            ("100", "A", "10000004", "MIX-01", "1000"), ("100", "A", "10000009", "MAINT-01", "1000")]),
        "AFVC": _t("MANDT STRING; AUFPL STRING; APLZL STRING; VORNR STRING; ARBID STRING; WERKS STRING; RUECK STRING", [
            ("100", "0000000011", "00000001", "0010", "10000001", "1000", "0000500011"),
            ("100", "0000000011", "00000002", "0020", "10000002", "1000", "0000500012"),
            ("100", "0000000011", "00000003", "0030", "10000003", "1000", "0000500013"),
            ("100", "0000000012", "00000001", "0010", "10000001", "1000", "0000500021"),
            ("100", "0000000012", "00000002", "0020", "10000002", "1000", "0000500022"),
            ("100", "0000000013", "00000001", "0010", "10000002", "1000", "0000500031"),
            ("100", "0000000014", "00000001", "0010", "10000004", "1000", "0000500041"),
            ("100", "0000000015", "00000001", "0010", "10000009", "1000", "0000500051")]),
        # (routing, counter, operation quantity, yield, scrap, rework, unit, planned work, confirmed work, work unit, latest scheduled finish, actual start, actual finish)
        "AFVV": _t(f"MANDT STRING; AUFPL STRING; APLZL STRING; MGVRG {_Q}; LMNGA {_Q}; XMNGA {_Q}; RMNGA {_Q}; MEINH STRING; ARBEI {_Q}; ISMNW {_Q}; "
                   "ARBEH STRING; SSEDD DATE; ISDD DATE; IEDD DATE", [
            ("100", "0000000011", "00000001", 100.0, 100.0, 0.0, 0.0, "ST", 2.0, 2.0, "H", d(2026, 12, 10), d(2026, 12, 9), d(2026, 12, 10)),
            ("100", "0000000011", "00000002", 100.0, 98.0, 2.0, 0.0, "ST", 3.0, 3.5, "H", d(2026, 12, 12), d(2026, 12, 11), d(2026, 12, 13)),
            ("100", "0000000011", "00000003", 100.0, 0.0, 0.0, 0.0, "ST", 2.0, 0.0, "H", d(2026, 12, 14), None, None),         # late, not started
            ("100", "0000000012", "00000001", 4.0, 4.0, 0.0, 0.0, "KAR", 1.0, 1.0, "H", d(2026, 12, 16), d(2026, 12, 15), d(2026, 12, 15)),
            ("100", "0000000012", "00000002", 40.0, 10.0, 0.0, 0.0, "ST", 2.0, 0.5, "H", d(2026, 12, 21), d(2026, 12, 17), None),
            ("100", "0000000013", "00000001", 60.0, 60.0, 0.0, 0.0, "ST", 2.0, 2.5, "H", d(2026, 12, 12), d(2026, 12, 14), d(2026, 12, 16)),
            ("100", "0000000014", "00000001", 500.0, 500.0, 0.0, 0.0, "KG", 4.0, 4.0, "H", d(2026, 12, 11), d(2026, 12, 10), d(2026, 12, 11)),
            ("100", "0000000015", "00000001", 0.0, 0.0, 0.0, 0.0, "", 3.0, 3.0, "H", d(2026, 12, 10), d(2026, 12, 9), None)]),  # maintenance, still open
        # (confirmation, counter, order, routing, counter of the operation, yield, scrap, unit, cancelled, counter it cancels, posting date, work, unit)
        "AFRU": _t(f"MANDT STRING; RUECK STRING; RMZHL STRING; AUFNR STRING; AUFPL STRING; APLZL STRING; LMNGA {_Q}; XMNGA {_Q}; MEINH STRING; "
                   f"STOKZ STRING; STZHL STRING; BUDAT DATE; ISMNW {_Q}; ISMNE STRING", [
            ("100", "0000500011", "00000001", _O1, "0000000011", "00000001", 100.0, 0.0, "ST", "", "00000000", d(2026, 12, 10), 2.0, "H"),
            ("100", "0000500012", "00000001", _O1, "0000000011", "00000002", 50.0, 0.0, "ST", "", "00000000", d(2026, 12, 11), 1.5, "H"),
            ("100", "0000500012", "00000002", _O1, "0000000011", "00000002", 30.0, 0.0, "ST", "", "00000000", d(2026, 12, 12), 1.0, "H"),
            ("100", "0000500012", "00000003", _O1, "0000000011", "00000002", 20.0, 0.0, "ST", "X", "00000000", d(2026, 12, 13), 1.0, "H"),   # the final one, cancelled
            ("100", "0000500012", "00000004", _O1, "0000000011", "00000002", 20.0, 0.0, "ST", "", "00000003", d(2026, 12, 13), 1.0, "H"),    # the row that cancels it
            ("100", "0000500012", "00000005", _O1, "0000000011", "00000002", 18.0, 2.0, "ST", "", "00000000", d(2026, 12, 13), 1.0, "H"),    # entered again, with scrap
            ("100", "0000500021", "00000001", _O2, "0000000012", "00000001", 4.0, 0.0, "KAR", "", "00000000", d(2026, 12, 15), 1.0, "H"),
            ("100", "0000500022", "00000001", _O2, "0000000012", "00000002", 10.0, 0.0, "ST", "", "00000000", d(2026, 12, 17), 0.5, "H"),
            ("100", "0000500031", "00000001", _O3, "0000000013", "00000001", 60.0, 0.0, "ST", "", "00000000", d(2026, 12, 16), 2.5, "H"),
            ("100", "0000500041", "00000001", _O4, "0000000014", "00000001", 500.0, 0.0, "KG", "", "00000000", d(2026, 12, 11), 4.0, "H"),
            ("100", "0000500051", "00000001", _MO1, "0000000015", "00000001", 0.0, 0.0, "", "", "00000000", d(2026, 12, 9), 3.0, "H")]),     # maintenance work
    }


def _maintenance() -> dict:
    d = date
    never = d(9999, 12, 31)
    return {
        **_shared(),
        "AUFK": _orders([("100", _MO1, "30", "PM01", "1000", "", "000000"), ("100", _MO2, "30", "PM01", "1000", "", "000000")]),
        "AFIH": _t("MANDT STRING; AUFNR STRING; EQUNR STRING", [("100", _MO1, _PRESS), ("100", _MO2, _PAINT)]),
        "EQUI": _t("MANDT STRING; EQUNR STRING; EQTYP STRING; EQART STRING", [("100", _PRESS, "M", "PRESS"), ("100", _SAW, "M", "SAW"), ("100", _PAINT, "M", "ROBOT")]),
        "EQUZ": _t("MANDT STRING; EQUNR STRING; DATBI DATE; EQLFN STRING; DATAB DATE; ILOAN STRING", [
            ("100", _PRESS, never, "001", d(2020, 1, 1), "000000000001"),
            ("100", _SAW, never, "001", d(2020, 1, 1), "000000000002"),
            ("100", _PAINT, d(2026, 11, 30), "001", d(2024, 1, 1), "000000000003"),                   # the robot's first place
            ("100", _PAINT, never, "001", d(2026, 12, 1), "000000000004")]),                          # moved on 1 December
        "ILOA": _t("MANDT STRING; ILOAN STRING; TPLNR STRING; SWERK STRING", [
            ("100", "000000000001", "PL1-PRESS", "1000"), ("100", "000000000002", "PL1-SAW", "1000"),
            ("100", "000000000003", "PL1-PAINT-A", "1000"), ("100", "000000000004", "PL1-PAINT-B", "1000")]),
        "IFLOT": _t("MANDT STRING; TPLNR STRING; FLTYP STRING", [
            ("100", "PL1-PRESS", "M"), ("100", "PL1-SAW", "M"), ("100", "PL1-PAINT-A", "M"), ("100", "PL1-PAINT-B", "M")]),
        "QMEL": _t("MANDT STRING; QMNUM STRING; QMART STRING; QMDAT DATE; QMTXT STRING", [
            ("100", "000010000001", "M2", d(2026, 12, 7), "Press stopped"), ("100", "000010000002", "M2", d(2026, 12, 9), "Press stopped"),
            ("100", "000010000003", "M2", d(2026, 12, 14), "Press stopped"), ("100", "000010000004", "M2", d(2026, 12, 17), "Press stopped"),
            ("100", "000010000005", "M2", d(2026, 12, 7), "Press does not start"), ("100", "000010000006", "M2", d(2026, 12, 10), "Saw blade worn"),
            ("100", "000010000007", "M2", d(2026, 12, 3), "Robot fault"), ("100", "000010000008", "Q1", d(2026, 12, 11), "Scratches on delivered parts")]),
        # (notification, equipment, breakdown, start date, start time, end date, end time, duration, unit)
        "QMIH": _t(f"MANDT STRING; QMNUM STRING; EQUNR STRING; MSAUS STRING; AUSVN DATE; AUZTV STRING; AUSBS DATE; AUZTB STRING; AUSZT {_Q}; MAUEH STRING", [
            ("100", "000010000001", _PRESS, "X", d(2026, 12, 7), "06:10:00", d(2026, 12, 7), "09:10:00", 3.0, "H"),
            ("100", "000010000002", _PRESS, "X", d(2026, 12, 9), "14:00:00", d(2026, 12, 9), "15:30:00", 90.0, "MIN"),          # in minutes
            ("100", "000010000003", _PRESS, "X", d(2026, 12, 14), "22:30:00", d(2026, 12, 15), "01:30:00", 3.0, "H"),          # across midnight
            ("100", "000010000004", _PRESS, "X", d(2026, 12, 17), "08:00:00", None, "00:00:00", 0.0, ""),                      # no end yet
            ("100", "000010000005", _PRESS, "X", d(2026, 12, 7), "06:10:00", d(2026, 12, 7), "09:10:00", 3.0, "H"),            # 10000001 once more
            ("100", "000010000006", _SAW, "", d(2026, 12, 10), "10:00:00", d(2026, 12, 10), "12:00:00", 2.0, "H"),             # no breakdown indicator
            ("100", "000010000007", _PAINT, "X", d(2026, 12, 3), "07:00:00", d(2026, 12, 3), "08:00:00", 1.0, "H")]),
        # Prepared for the time link: one timestamp per date and time pair, and the plant's own name of the machine.
        "stop_events": _t("QMNUM STRING; EQUNR STRING; machine STRING; stopped_at TIMESTAMP", [
            ("000010000001", _PRESS, "Press 01", "2026-12-07 06:10:00"), ("000010000002", _PRESS, "Press 01", "2026-12-09 14:00:00"),
            ("000010000003", _PRESS, "Press 01", "2026-12-14 22:30:00"), ("000010000004", _PRESS, "Press 01", "2026-12-17 08:00:00"),
            ("000010000005", _PRESS, "Press 01", "2026-12-07 06:10:00"), ("000010000006", _SAW, "Saw 01", "2026-12-10 10:00:00"),
            ("000010000007", _PAINT, "Paint 01", "2026-12-03 07:00:00")]),
        "operation_times": _t("AUFNR STRING; VORNR STRING; machine STRING; started_at TIMESTAMP; finished_at TIMESTAMP", [
            (_O1, "0010", "SAW-01", "2026-12-10 09:00:00", "2026-12-10 13:00:00"),
            (_O1, "0020", "PRESS-01", "2026-12-07 05:00:00", "2026-12-07 11:00:00"),
            (_O2, "0010", "SAW-01", "2026-12-05 08:00:00", "2026-12-05 10:00:00"),
            (_O2, "0020", "PRESS-01", "2026-12-09 13:00:00", "2026-12-09 17:00:00"),
            (_O2, "0030", "PRESS-01", "2026-12-17 07:00:00", "2026-12-18 06:00:00"),
            (_O3, "0010", "PRESS-01", "2026-12-14 21:00:00", "2026-12-15 03:00:00"),
            (_O3, "0030", "PAINT-01", "2026-12-16 08:00:00", "2026-12-16 12:00:00")]),
    }


def tables(sample: str = "production_orders") -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """{table: (columns, Spark types, rows)} of one sample."""
    if sample not in SAMPLES:
        raise ValueError(f"unknown sample {sample!r}; one of {', '.join(SAMPLES)}")
    return {"production_orders": _production_orders, "maintenance": _maintenance}[sample]()


# What the checks should find on these rows; tests/test_sapplant1_modules.py compares the engine's answer with this.
EXPECTED = {
    "production_orders": {
        "tables": 12, "orphans": [], "row_checks": {"RC13": 2, "RC14": 2, "RC15": 1, "RC16": 3, "RC17": 3},
        "orders": {"in_aufk": 6, "production_or_process": 4, "late": 1, "late_and_someone_waits": 1, "finished_late": 1},
        "late_operations": {"without_the_order_category": 2, "production_or_process": 1},
        "operation_0020": {"planned": 100.0, "yield": 98.0, "scrap": 2.0, "confirmation_rows": 5, "yield_over_all_rows": 138.0,
                           "yield_without_cancelled": 98.0, "yield_rows_plus_operation_total": 196.0},
        "order_1000001_hours": {"planned": 7.0, "confirmed": 5.5},
        "hours_confirmed": {"all_rows": 18.5, "without_cancelled": 16.5, "production_without_cancelled": 13.5},
        "waiting": [{"order": _O1, "operation": "0030", "sales_order": "0000000501", "customer": "Alpha AB"}],
    },
    "maintenance": {
        "tables": 15, "orphans": [], "row_checks": {"RC13": 2, "RC18": 1, "RC19": 1, "RC20": 2, "RC21": 1, "RC22": 1},
        "notifications": {"all": 8, "maintenance": 7},
        "stops_by_indicator": {"Press": 5, "Robot": 1}, "stops_by_dates": {"Press": 5, "Robot": 1, "Saw": 1},
        "press_hours": {"duration_column_summed": 99.0, "converted_by_unit": 10.5, "from_start_and_end": 10.5, "by_dates_alone": 24.0,
                        "once_per_stop": 7.5, "once_per_stop_with_the_open_one": 31.5},
        "robot_stops": {"joined_without_a_date": 2, "joined_on_the_date": 1, "place_on_the_date": "PL1-PAINT-B"},
        "time_link": {"stops": 7, "operations": 7, "machines_written_the_same": 0, "machines_the_same_after_normalising": 3,
                      "operations_with_a_stop": 5, "pairs": 6, "most_stops_on_one_operation": 2, "stops_in_no_operation": 1},
    },
}


def schema(sample: str = "production_orders", name: str = "sap"):
    from .schema import Column, Schema, Table
    s = Schema(schema=name)
    for table, (cols, types, _rows) in tables(sample).items():
        s.tables[table] = Table(table, [Column(c, k.lower()) for c, k in zip(cols, types)], schema=name)
    return s


def source(sample: str = "production_orders", name: str = "sap"):
    """The sample's rows in an in-memory SQLite database, as a local Source."""
    import sqlite3
    from .factory_demo import sqlite_time_sql
    from .platforms.local import Source, _sqlite_execute
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute(f"ATTACH DATABASE ':memory:' AS [{name}]")
    for table, (cols, types, rows) in tables(sample).items():
        defs = ", ".join(f"[{c}] {'TEXT' if t in ('STRING', 'TIMESTAMP', 'DATE') else t}" for c, t in zip(cols, types))
        con.execute(f"CREATE TABLE [{name}].[{table}] ({defs})")
        data = [tuple(v.isoformat() if isinstance(v, date) else v for v in r) for r in rows]
        con.executemany(f"INSERT INTO [{name}].[{table}] VALUES ({','.join('?' * len(cols))})", data)
    run = _sqlite_execute(con)
    return Source("folder", f"Sample for the SAP module {sample} ({LABEL}; fabric_backend.sap_plant_demo)", schema(sample, name),
                  lambda sql: run(sqlite_time_sql(sql)), "sqlite", [f"Synthetic rows from fabric_backend.sap_plant_demo: {LABEL}."], con.close)


def _numbers(sample: str, src) -> dict:
    """The sums and counts the documentation quotes, asked of the rows with plain SQL."""
    s = src.schema.schema
    one = lambda sql: next(iter(src.execute(sql)))["x"]
    rows = lambda sql: [dict(r) for r in src.execute(sql)]
    t = lambda name: f"[{s}].[{name}]"
    if sample == "production_orders":
        made = "k.AUTYP IN ('10', '40')"
        live = lambda a="": f"{a}STOKZ = '' AND REPLACE({a}STZHL, '0', '') = ''"        # neither cancelled nor the row that cancels
        ops = (f"FROM {t('AFVV')} AS v JOIN {t('AFVC')} AS c ON c.MANDT = v.MANDT AND c.AUFPL = v.AUFPL AND c.APLZL = v.APLZL "
               f"JOIN {t('AFKO')} AS o ON o.MANDT = c.MANDT AND o.AUFPL = c.AUFPL JOIN {t('AUFK')} AS k ON k.MANDT = o.MANDT AND k.AUFNR = o.AUFNR")
        late_op = f"v.IEDD IS NULL AND v.SSEDD < '{TODAY}'"
        late = (f"FROM {t('AUFK')} AS k JOIN {t('AFKO')} AS o ON o.MANDT = k.MANDT AND o.AUFNR = k.AUFNR JOIN {t('AFPO')} AS p ON p.MANDT = o.MANDT "
                f"AND p.AUFNR = o.AUFNR WHERE {made} AND o.GLTRP < '{TODAY}' AND p.WEMNG < p.PSMNG")
        op2 = "AUFPL = '0000000011' AND APLZL = '00000002'"
        return {
            "orders": {"in_aufk": one(f"SELECT COUNT(*) AS x FROM {t('AUFK')}"),
                       "production_or_process": one(f"SELECT COUNT(*) AS x FROM {t('AUFK')} AS k WHERE {made}"),
                       "late": one(f"SELECT COUNT(*) AS x {late}"), "late_and_someone_waits": one(f"SELECT COUNT(*) AS x {late} AND k.KDAUF <> ''"),
                       "finished_late": one(f"SELECT COUNT(*) AS x FROM {t('AUFK')} AS k JOIN {t('AFKO')} AS o ON o.MANDT = k.MANDT AND o.AUFNR = k.AUFNR "
                                            f"WHERE {made} AND o.GETRI > o.GLTRS")},
            "late_operations": {"without_the_order_category": one(f"SELECT COUNT(*) AS x {ops} WHERE {late_op}"),
                                "production_or_process": one(f"SELECT COUNT(*) AS x {ops} WHERE {late_op} AND {made}")},
            "operation_0020": {
                "planned": one(f"SELECT MGVRG AS x FROM {t('AFVV')} WHERE {op2}"), "yield": one(f"SELECT LMNGA AS x FROM {t('AFVV')} WHERE {op2}"),
                "scrap": one(f"SELECT XMNGA AS x FROM {t('AFVV')} WHERE {op2}"),
                "confirmation_rows": one(f"SELECT COUNT(*) AS x FROM {t('AFRU')} WHERE {op2}"),
                "yield_over_all_rows": one(f"SELECT SUM(LMNGA) AS x FROM {t('AFRU')} WHERE {op2}"),
                "yield_without_cancelled": one(f"SELECT SUM(LMNGA) AS x FROM {t('AFRU')} WHERE {op2} AND {live()}"),
                "yield_rows_plus_operation_total": one(f"SELECT (SELECT SUM(LMNGA) FROM {t('AFRU')} WHERE {op2} AND {live()}) + "
                                                       f"(SELECT LMNGA FROM {t('AFVV')} WHERE {op2}) AS x")},
            "order_1000001_hours": {"planned": one(f"SELECT SUM(ARBEI) AS x FROM {t('AFVV')} WHERE AUFPL = '0000000011'"),
                                    "confirmed": one(f"SELECT SUM(ISMNW) AS x FROM {t('AFVV')} WHERE AUFPL = '0000000011'")},
            "hours_confirmed": {"all_rows": one(f"SELECT SUM(ISMNW) AS x FROM {t('AFRU')}"),
                                "without_cancelled": one(f"SELECT SUM(ISMNW) AS x FROM {t('AFRU')} WHERE {live()}"),
                                "production_without_cancelled": one(f"SELECT SUM(r.ISMNW) AS x FROM {t('AFRU')} AS r JOIN {t('AUFK')} AS k "
                                                                    f"ON k.MANDT = r.MANDT AND k.AUFNR = r.AUFNR WHERE {live('r.')} AND {made}")},
            "waiting": rows(f"SELECT k.AUFNR AS [order], c.VORNR AS operation, k.KDAUF AS sales_order, n.NAME1 AS customer {ops} "
                            f"JOIN {t('VBAK')} AS h ON h.MANDT = k.MANDT AND h.VBELN = k.KDAUF JOIN {t('KNA1')} AS n ON n.MANDT = h.MANDT AND n.KUNNR = h.KUNNR "
                            f"WHERE {late_op} AND {made} ORDER BY 1, 2"),
        }
    q, e = t("QMIH"), t("EQUI")
    kind = "CASE e.EQART WHEN 'PRESS' THEN 'Press' WHEN 'SAW' THEN 'Saw' ELSE 'Robot' END"
    per = lambda where: {r["m"]: r["n"] for r in rows(f"SELECT {kind} AS m, COUNT(*) AS n FROM {q} AS i JOIN {e} AS e ON e.MANDT = i.MANDT "
                                                      f"AND e.EQUNR = i.EQUNR WHERE {where} GROUP BY 1 ORDER BY 1")}
    press = f"EQUNR = '{_PRESS}' AND MSAUS = 'X'"
    start, end = "AUSVN || ' ' || AUZTV", "AUSBS || ' ' || AUZTB"
    hours = f"(julianday({end}) - julianday({start})) * 24"
    stops = f"(SELECT DISTINCT EQUNR, AUSVN, AUZTV, AUSBS, AUZTB FROM {q} WHERE {press}) AS d"
    robot = f"FROM {q} AS i JOIN {t('EQUZ')} AS z ON z.MANDT = i.MANDT AND z.EQUNR = i.EQUNR WHERE i.EQUNR = '{_PAINT}'"
    on_date = "i.AUSVN BETWEEN z.DATAB AND z.DATBI"
    return {
        "notifications": {"all": one(f"SELECT COUNT(*) AS x FROM {t('QMEL')}"), "maintenance": one(f"SELECT COUNT(*) AS x FROM {t('QMEL')} WHERE QMART = 'M2'")},
        "stops_by_indicator": per("i.MSAUS = 'X'"), "stops_by_dates": per("i.AUSVN IS NOT NULL"),
        "press_hours": {
            "duration_column_summed": one(f"SELECT SUM(AUSZT) AS x FROM {q} WHERE {press}"),
            "converted_by_unit": one(f"SELECT SUM(CASE MAUEH WHEN 'MIN' THEN AUSZT / 60.0 ELSE AUSZT END) AS x FROM {q} WHERE {press}"),
            "from_start_and_end": one(f"SELECT ROUND(SUM({hours}), 2) AS x FROM {q} WHERE {press} AND AUSBS IS NOT NULL"),
            "by_dates_alone": one(f"SELECT SUM((julianday(AUSBS) - julianday(AUSVN)) * 24) AS x FROM {q} WHERE {press} AND AUSBS IS NOT NULL"),
            "once_per_stop": one(f"SELECT ROUND(SUM({hours}), 2) AS x FROM {stops} WHERE AUSBS IS NOT NULL"),
            "once_per_stop_with_the_open_one": one(f"SELECT ROUND(SUM((julianday(CASE WHEN AUSBS IS NULL THEN '{NOW}' ELSE {end} END) - julianday({start})) * 24), 2) "
                                                   f"AS x FROM {stops}")},
        "robot_stops": {"joined_without_a_date": one(f"SELECT COUNT(*) AS x {robot}"), "joined_on_the_date": one(f"SELECT COUNT(*) AS x {robot} AND {on_date}"),
                        "place_on_the_date": one(f"SELECT l.TPLNR AS x FROM {q} AS i JOIN {t('EQUZ')} AS z ON z.MANDT = i.MANDT AND z.EQUNR = i.EQUNR "
                                                 f"JOIN {t('ILOA')} AS l ON l.MANDT = z.MANDT AND l.ILOAN = z.ILOAN WHERE i.EQUNR = '{_PAINT}' AND {on_date}")},
    }


ENTRY = {"event": "stop_events", "at": "stopped_at", "interval": "operation_times", "from": "started_at", "to": "finished_at",
         "on": ["machine", "machine"], "shift_minutes": 0}
KEYS = {"operation_times": ["AUFNR", "VORNR"], "stop_events": ["QMNUM"]}


def time_link() -> dict:
    """What the link through a machine and a time counts on the maintenance sample (time_links.py, rule T1), with
    KRUSGRAPH_TIME_LINKS on for this run only: the candidate the rule finds, the counts, what a person is asked, and, by
    plain SQL over the link, which production orders and customers were on the machine when it stopped."""
    from . import sap_modules, time_links
    from .infer import plan
    before = {k: os.environ.get(k) for k in (sap_modules.FLAG, time_links.SWITCH)}
    os.environ.update({sap_modules.FLAG: "1", time_links.SWITCH: "1"})
    src = source("maintenance")
    try:
        p = plan(src.schema, keys=KEYS)
        found = time_links.candidates(p)
        link = time_links.resolve(p, ENTRY)
        k = time_links.count(p, link, src.execute)
        s = src.schema.schema
        norm = lambda x: f"UPPER(REPLACE(REPLACE(REPLACE(TRIM({x}), '-', ''), ' ', ''), '_', ''))"
        held = [dict(r) for r in src.execute(
            f"SELECT o.AUFNR AS [order], o.VORNR AS operation, o.machine AS machine, COUNT(*) AS stops, COUNT(DISTINCT e.stopped_at) AS different_stops, "
            f"COALESCE(n.NAME1, '') AS customer FROM [{s}].[operation_times] AS o JOIN [{s}].[stop_events] AS e ON {norm('e.machine')} = {norm('o.machine')} "
            f"AND e.stopped_at >= o.started_at AND e.stopped_at < o.finished_at JOIN [{s}].[AUFK] AS k ON k.AUFNR = o.AUFNR "
            f"LEFT JOIN [{s}].[VBAK] AS h ON h.MANDT = k.MANDT AND h.VBELN = k.KDAUF LEFT JOIN [{s}].[KNA1] AS n ON n.MANDT = h.MANDT AND n.KUNNR = h.KUNNR "
            f"GROUP BY 1, 2, 3, 6 ORDER BY 1, 2")]
        return {"rule": time_links.RULE, "candidates": [{x: c[x] for x in ("event", "at", "interval", "from", "to", "on")} for c in found],
                "entry": dict(ENTRY), "counts": k, "asked": [a["about"] for a in time_links.ask(link, k)],
                "orders_on_the_machine_when_it_stopped": held,
                "numbers": {"stops": k["event"]["rows"], "operations": k["interval"]["rows"],
                            "machines_written_the_same": k["machines"]["equal_as_written"],
                            "machines_the_same_after_normalising": k["machines"]["equal_after_normalising"],
                            "operations_with_a_stop": k["match"]["with_readings"], "pairs": k["match"]["pairs"],
                            "most_stops_on_one_operation": k["match"]["most_readings_on_one"],
                            "stops_in_no_operation": k["match"].get("readings_in_none")}}
    finally:
        src.close()
        for key, val in before.items():
            os.environ.pop(key, None) if val is None else os.environ.__setitem__(key, val)


def facts(sample: str = "production_orders") -> dict:
    """What the engine finds on one sample, measured now, with KRUSGRAPH_SAP_MODULES and KRUSGRAPH_ROW_CHECKS on for this
    run only: the plan, validate_plan's counts, the orphans, the row checks, and the sums the documentation quotes."""
    from . import evidence, row_checks, sap_modules
    from .infer import plan
    before = {k: os.environ.get(k) for k in (sap_modules.FLAG, row_checks.FLAG)}
    os.environ.update({sap_modules.FLAG: "1", row_checks.FLAG: "1"})
    src = source(sample)
    try:
        p = plan(src.schema, execute=src.execute)
        v = evidence.validate(p, src.execute, max_items=200)
        rels = v["relationships"]
        checks = row_checks.check(p, src.execute) or {"findings": []}
        out = {
            "sample": sample, "label": LABEL, "today": TODAY, "tables": len(src.schema.tables),
            "pack_tables": sorted((p.pack or {}).get("tables", {}).values()),
            "keys": {t: {"columns": list(k), "rule": r} for t, (k, r) in p.keys.items()},
            "keyless": list(p.keyless),
            "links": [{"source": x.source, "source_cols": list(x.source_cols), "target": x.target, "target_cols": list(x.target_cols), "rule": x.rule}
                      for x in p.relationships],
            "keys_checked": len(v["keys"]), "keys_unique": sum(1 for k in v["keys"] if str(k.get("verdict", "")).startswith("unique")),
            "links_checked": len(rels), "links_held": sum(1 for r in rels if not r.get("orphans")),
            "orphans": [{"source": r["source"], "columns": list(r["columns"]), "target": r["target"], "orphans": r["orphans"]} for r in rels if r.get("orphans")],
            "row_checks": [{"rule": f["rule"], "table": f["table"], "found": f["found"], "what": f["what"]} for f in checks["findings"]],
            "numbers": _numbers(sample, src),
        }
    finally:
        src.close()
        for key, val in before.items():
            os.environ.pop(key, None) if val is None else os.environ.__setitem__(key, val)
    if sample == "maintenance":
        out["time_link"] = time_link()
    return out


if __name__ == "__main__":
    import sys
    names = sys.argv[1:] or list(SAMPLES)
    print(json.dumps([facts(n) for n in names] if len(names) > 1 else facts(names[0]), indent=1, ensure_ascii=False, default=str))
