"""Three small synthetic samples for the SAP modules of sap_modules.py, not SAP data (round SAPMOD1, 1 January 2027).

    python -m fabric_backend.sap_modules_demo                 # what the engine finds on each sample, as JSON
    python -m fabric_backend.sap_modules_demo warehouse_ewm   # one of inventory, inventory_s4, warehouse_ewm, production

Every value is made up: plant 1000, warehouse W001, materials numbered from 1. No row comes from an SAP system, an SAP
customer or SAP's own demo data. The table and column names are the ones the module files name with their public
sources, and the movement types are from a public list (sap_inv_movement_types). The rows are written from the pack, so a
run on them shows that the engine reads tables of this shape and what the checks say, never that the pack is right about SAP.
The switch KRUSGRAPH_SAP_MODULES must be on for the pack to know the tables; facts() turns it on for its own run only.

What is planted, and EXPECTED says what each check should find:

**inventory** (SAP ERP: MKPF and MSEG). Seven material documents in two weeks. Material 1 is received in boxes (10 KAR =
120 ST), issued, issued again by mistake and reversed, and moved between two storage locations.
- MENGE has no sign: summed plainly, material 1 moved 270 ST; with the sign (SHKZG H as minus) the stock is 90 ST, which
  is what MARD holds (50 + 40);
- the reversal (movement type 202) is a line of its own: 9 lines, of which two are a mistake and its reversal;
- one line was entered in boxes (ERFME KAR, MEINS ST): ERFMG summed over the lines adds boxes to pieces;
- the lines of document 4900000007 have no header in MKPF (a header the extract lost): an orphan, and a line without
  a posting date, so "goods movements per week" loses it;
- MARD is a level: summed over the join with the lines, the unrestricted stock of material 1 in location 0001 counts
  once per line.

**inventory_s4** (SAP S/4HANA: MATDOC). The same story in one table, plus one row that is no document line
(RECORD_TYPE MIG_DELTA, a migrated quantity), the mistaken issue marked CANCELLED, and the signed quantity in STOCK_QTY.
KEY1 to KEY6 are filled with made-up values that only keep the rows apart.

**warehouse_ewm** (landed as SCWM_ORDIM_C and so on, as a lakehouse cannot keep the slashes). Five confirmed and two open
warehouse tasks, three warehouse orders, four bins and one outbound delivery order.
- open tasks are in a table of their own: 2 open, 5 confirmed;
- the goods issue is a confirmed task too (no warehouse order): NISTM summed over all confirmed tasks of material 1
  is 156 ST, the picks are 84 ST;
- one pick was confirmed in boxes (ALTME KAR): NISTA summed adds boxes to pieces; one pick moved 8 of 10 asked for;
- CONFIRMED_AT is UTC and the warehouse is one hour ahead: the pick confirmed at 23:30 UTC on 14 December was done
  at 00:30 on 15 December in the warehouse;
- one task names a source bin that is not in SCWM_LAGP: an orphan;
- the delivery has its own number (DOCNO) and joins its items on a GUID; one item carries the GUID in another form
  (lower case with hyphens) and does not find its header.

**production**. Two production orders, their items, components and confirmations, and one bill of material link.
- AFRU holds three rows for one confirmation number: a confirmation, a second one and the cancellation of the second;
- one confirmation belongs to an order that is not a production order (no AFKO row): an orphan;
- one reservation belongs to no order (AUFNR blank): RESB is not only components;
- material 1 has two alternative bills of material in MAST: a join from the material repeats it.
"""
from __future__ import annotations

import json
import os
from datetime import date

LABEL = "synthetic, shaped like SAP tables, not SAP data"
SAMPLES = ("inventory", "inventory_s4", "warehouse_ewm", "production")
_Q, _D = "DECIMAL(13,3)", "DECIMAL(15,2)"
_M1, _M2 = "000000000000000001", "000000000000000002"
WAREHOUSE_UTC_OFFSET_HOURS = 1                       # the invented warehouse W001 is one hour ahead of UTC


def _t(spec: str, rows: list[tuple]) -> tuple[list[str], list[str], list[tuple]]:
    parts = [c.strip().split(None, 1) for c in spec.split(";")]
    return [c for c, _ in parts], [t for _, t in parts], rows


def _masters() -> dict:
    return {
        "MARA": _t("MANDT STRING; MATNR STRING; MEINS STRING", [("100", _M1, "ST"), ("100", _M2, "KG")]),
        "T001W": _t("MANDT STRING; WERKS STRING; NAME1 STRING", [("100", "1000", "Demo Plant 1000")]),
    }


# (document, line, posting date, movement type, material, storage location, side, quantity, unit, entered quantity, entered unit, order)
_MOVES = [
    ("4900000001", "0001", date(2026, 12, 7), "101", _M1, "0001", "S", 120.0, "ST", 10.0, "KAR", ""),
    ("4900000001", "0002", date(2026, 12, 7), "101", _M2, "0001", "S", 50.0, "KG", 50.0, "KG", ""),
    ("4900000002", "0001", date(2026, 12, 8), "201", _M1, "0001", "H", 30.0, "ST", 30.0, "ST", ""),
    ("4900000003", "0001", date(2026, 12, 9), "201", _M1, "0001", "H", 20.0, "ST", 20.0, "ST", ""),      # the mistake
    ("4900000004", "0001", date(2026, 12, 9), "202", _M1, "0001", "S", 20.0, "ST", 20.0, "ST", ""),      # its reversal
    ("4900000005", "0001", date(2026, 12, 15), "261", _M2, "0001", "H", 12.5, "KG", 12.5, "KG", "000001000001"),
    ("4900000006", "0001", date(2026, 12, 16), "311", _M1, "0001", "H", 40.0, "ST", 40.0, "ST", ""),
    ("4900000006", "0002", date(2026, 12, 16), "311", _M1, "0002", "S", 40.0, "ST", 40.0, "ST", ""),
    ("4900000007", "0001", date(2026, 12, 17), "101", _M2, "0001", "S", 10.0, "KG", 10.0, "KG", ""),     # its header is missing
]
_STOCK = _t(f"MANDT STRING; MATNR STRING; WERKS STRING; LGORT STRING; LABST {_Q}; INSME {_Q}; SPEME {_Q}", [
    ("100", _M1, "1000", "0001", 50.0, 0.0, 0.0), ("100", _M1, "1000", "0002", 40.0, 0.0, 0.0), ("100", _M2, "1000", "0001", 47.5, 0.0, 0.0)])
_PLANT = _t("MANDT STRING; MATNR STRING; WERKS STRING", [("100", _M1, "1000"), ("100", _M2, "1000")])
_UNITS = _t(f"MANDT STRING; MATNR STRING; MEINH STRING; UMREZ {_Q}; UMREN {_Q}", [
    ("100", _M1, "ST", 1.0, 1.0), ("100", _M1, "KAR", 12.0, 1.0), ("100", _M2, "KG", 1.0, 1.0)])


def _inventory() -> dict:
    heads = sorted({(m[0], m[2]) for m in _MOVES if m[0] != "4900000007"})
    return {
        **_masters(), "MARC": _PLANT, "MARD": _STOCK, "MARM": _UNITS,
        "MKPF": _t("MANDT STRING; MBLNR STRING; MJAHR STRING; BUDAT DATE", [("100", n, "2026", d) for n, d in heads]),
        "MSEG": _t(f"MANDT STRING; MBLNR STRING; MJAHR STRING; ZEILE STRING; BWART STRING; MATNR STRING; WERKS STRING; LGORT STRING; "
                   f"SHKZG STRING; MENGE {_Q}; MEINS STRING; ERFMG {_Q}; ERFME STRING; AUFNR STRING",
                   [("100", n, "2026", z, bw, mat, "1000", lg, side, q, u, eq, eu, order) for n, z, _d, bw, mat, lg, side, q, u, eq, eu, order in _MOVES]),
    }


def _inventory_s4() -> dict:
    rows = [("100", n, "2026", z, "", "", "", "MDOC", n, "2026", z, d, bw, mat, "1000", lg, side, q, u, -q if side == "H" else q, eq, eu, order,
             "X" if n == "4900000003" else "") for n, z, d, bw, mat, lg, side, q, u, eq, eu, order in _MOVES]
    rows.append(("100", "MIG0000001", "2026", "0001", "", "", "", "MIG_DELTA", "", "2026", "0000", date(2026, 1, 1), "", _M2, "1000", "0001", "S",
                 0.0, "KG", 0.0, 0.0, "KG", "", ""))
    return {
        **_masters(), "MARC": _PLANT, "MARD": _STOCK, "MARM": _UNITS,
        "MATDOC": _t(f"MANDT STRING; KEY1 STRING; KEY2 STRING; KEY3 STRING; KEY4 STRING; KEY5 STRING; KEY6 STRING; RECORD_TYPE STRING; MBLNR STRING; "
                     f"MJAHR STRING; ZEILE STRING; BUDAT DATE; BWART STRING; MATNR STRING; WERKS STRING; LGORT STRING; SHKZG STRING; MENGE {_Q}; "
                     f"MEINS STRING; STOCK_QTY {_Q}; ERFMG {_Q}; ERFME STRING; AUFNR STRING; CANCELLED STRING", rows),
    }


_G1, _G2 = "0050569A1B2C1EEFA0B1C2D3E4F50001", "0050569A1B2C1EEFA0B1C2D3E4F5"


def _ewm() -> dict:
    ts = lambda d, h, m: f"2026-12-{d:02d} {h:02d}:{m:02d}:00"                 # UTC, as the source keeps it
    task = (f"MANDT STRING; LGNUM STRING; TANUM STRING; TAPOS STRING; WHO STRING; MATNR STRING; MEINS STRING; ALTME STRING; VSOLM {_Q}; NISTM {_Q}; "
            f"DMENG {_Q}; VSOLA {_Q}; NISTA {_Q}; VLPLA STRING; NLPLA STRING; CREATED_AT TIMESTAMP; CONFIRMED_AT TIMESTAMP")
    return {
        "SCWM_LAGP": _t("MANDT STRING; LGNUM STRING; LGPLA STRING; LGTYP STRING; LGBER STRING; LPTYP STRING; KZLER STRING", [
            ("100", "W001", "A-01-01", "0010", "0001", "P1", ""), ("100", "W001", "A-01-02", "0010", "0001", "P1", ""),
            ("100", "W001", "B-02-01", "0010", "0002", "P1", ""), ("100", "W001", "GI-ZONE", "9020", "0001", "", "")]),
        "SCWM_WHO": _t("MANDT STRING; LGNUM STRING; WHO STRING; QUEUE STRING; CREATED_AT TIMESTAMP; CONFIRMED_AT TIMESTAMP", [
            ("100", "W001", "0002000001", "PICK", ts(14, 7, 0), ts(14, 7, 40)), ("100", "W001", "0002000002", "PICK", ts(14, 8, 0), ts(14, 23, 30)),
            ("100", "W001", "0002000003", "PICK", ts(15, 6, 0), None)]),
        "SCWM_ORDIM_C": _t(task, [
            ("100", "W001", "000100000001", "0001", "0002000001", _M1, "ST", "ST", 24.0, 24.0, 0.0, 24.0, 24.0, "A-01-01", "GI-ZONE", ts(14, 7, 0), ts(14, 7, 15)),
            ("100", "W001", "000100000002", "0001", "0002000001", _M1, "ST", "KAR", 48.0, 48.0, 0.0, 4.0, 4.0, "A-01-02", "GI-ZONE", ts(14, 7, 0), ts(14, 7, 40)),
            ("100", "W001", "000100000003", "0001", "0002000002", _M2, "KG", "KG", 10.0, 8.0, 2.0, 10.0, 8.0, "B-02-01", "GI-ZONE", ts(14, 8, 0), ts(14, 23, 30)),
            ("100", "W001", "000100000004", "0001", "0002000002", _M1, "ST", "ST", 12.0, 12.0, 0.0, 12.0, 12.0, "C-09-09", "GI-ZONE", ts(14, 8, 0), ts(14, 8, 5)),
            ("100", "W001", "000100000005", "0001", "", _M1, "ST", "ST", 72.0, 72.0, 0.0, 72.0, 72.0, "GI-ZONE", "", ts(14, 9, 0), ts(14, 9, 0))]),
        "SCWM_ORDIM_O": _t("MANDT STRING; LGNUM STRING; TANUM STRING; TAPOS STRING; WHO STRING; MATNR STRING; MEINS STRING; "
                           f"VSOLM {_Q}; VLPLA STRING; NLPLA STRING; CREATED_AT TIMESTAMP", [
            ("100", "W001", "000100000006", "0001", "0002000003", _M1, "ST", 36.0, "A-01-01", "GI-ZONE", ts(15, 6, 0)),
            ("100", "W001", "000100000007", "0001", "0002000003", _M2, "KG", 5.0, "B-02-01", "GI-ZONE", ts(15, 6, 0))]),
        "SCDL_DB_PROCH_O": _t("MANDT STRING; DOCID STRING; DOCNO STRING; DOCTYPE STRING", [("100", _G1, "00000000000000000123", "OUTB")]),
        "SCDL_DB_PROCI_O": _t("MANDT STRING; DOCID STRING; ITEMID STRING; DOCNO STRING; ITEMNO STRING; PRODUCTNO STRING", [
            ("100", _G1, _G2 + "0011", "00000000000000000123", "0000000010", _M1),
            ("100", _G1, _G2 + "0012", "00000000000000000123", "0000000020", _M2),
            ("100", "0050569a-1b2c-1eef-a0b1-c2d3e4f50001", _G2 + "0013", "00000000000000000123", "0000000030", _M1)]),
    }


def _production() -> dict:
    o1, o2 = "000001000001", "000001000002"
    return {
        **_masters(),
        "AFKO": _t("MANDT STRING; AUFNR STRING", [("100", o1), ("100", o2)]),
        "AFPO": _t("MANDT STRING; AUFNR STRING; POSNR STRING; MATNR STRING; WERKS STRING", [("100", o1, "0001", _M1, "1000"), ("100", o2, "0001", _M1, "1000")]),
        "RESB": _t(f"MANDT STRING; RSNUM STRING; RSPOS STRING; RSART STRING; AUFNR STRING; MATNR STRING; WERKS STRING; LGORT STRING; "
                   f"BDMNG {_Q}; ENMNG {_Q}; MEINS STRING", [
            ("100", "0000000071", "0001", "", o1, _M2, "1000", "0001", 12.5, 12.5, "KG"),
            ("100", "0000000072", "0001", "", o2, _M2, "1000", "0001", 25.0, 0.0, "KG"),
            ("100", "0000000073", "0001", "", "", _M2, "1000", "0001", 3.0, 0.0, "KG")]),                       # a reservation of no order
        "AFRU": _t(f"MANDT STRING; RUECK STRING; RMZHL STRING; AUFNR STRING; VORNR STRING; BUDAT DATE; WERKS STRING; ISMNW {_Q}; ISMNE STRING", [
            ("100", "0000500001", "00000001", o1, "0010", date(2026, 12, 15), "1000", 4.0, "H"),
            ("100", "0000500001", "00000002", o1, "0010", date(2026, 12, 15), "1000", 6.0, "H"),               # confirmed by mistake
            ("100", "0000500001", "00000003", o1, "0010", date(2026, 12, 16), "1000", 6.0, "H"),               # its cancellation
            ("100", "0000500009", "00000001", "000004000001", "0010", date(2026, 12, 16), "1000", 2.0, "H")]),  # not a production order
        "MAST": _t("MANDT STRING; MATNR STRING; WERKS STRING; STLAN STRING; STLNR STRING; STLAL STRING", [
            ("100", _M1, "1000", "1", "00000010", "01"), ("100", _M1, "1000", "1", "00000010", "02")]),
    }


def tables(sample: str = "inventory", slashes: bool = False) -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """{table: (columns, Spark types, rows)} of one sample. slashes: the warehouse tables under SAP's own names
    (`/SCWM/ORDIM_C`), for a store that keeps them, instead of the landed ones (`SCWM_ORDIM_C`)."""
    if sample not in SAMPLES:
        raise ValueError(f"unknown sample {sample!r}; one of {', '.join(SAMPLES)}")
    out = {"inventory": _inventory, "inventory_s4": _inventory_s4, "warehouse_ewm": _ewm, "production": _production}[sample]()
    if slashes:
        out = {("/" + t.replace("_", "/", 1) if t.startswith(("SCWM_", "SCDL_")) else t): v for t, v in out.items()}
    return out


# What the checks should find on these rows; tests/test_sapmod1_modules.py compares the engine's answer with this.
EXPECTED = {
    "inventory": {"tables": 7, "orphans": [("MSEG", "MKPF", 1)], "row_checks": {"RC7": 4, "RC8": 1},
                  "material_1": {"plain_sum": 270.0, "signed_sum": 90.0, "stock": 90.0, "entered_sum": 160.0}, "lines": 9, "lines_with_a_date": 8},
    "inventory_s4": {"tables": 6, "orphans": [], "row_checks": {"RC7": 4, "RC8": 1, "RC9": 1, "RC10": 1},
                     "material_1": {"plain_sum": 270.0, "signed_sum": 90.0, "stock": 90.0, "entered_sum": 160.0}, "lines": 9, "rows": 10},
    "warehouse_ewm": {"tables": 6, "orphans": [("SCWM_ORDIM_C", "SCWM_LAGP", 1), ("SCDL_DB_PROCI_O", "SCDL_DB_PROCH_O", 1)],
                      "row_checks": {"RC11": 1, "RC12": 1}, "confirmed": 5, "open": 2,
                      "material_1": {"all_confirmed": 156.0, "picks": 84.0, "alternative_sum": 112.0},
                      "picks_per_hour_utc": {"07": 2, "08": 1, "23": 1}, "picks_per_hour_warehouse": {"00": 1, "08": 2, "09": 1}},
    "production": {"tables": 7, "orphans": [("AFRU", "AFKO", 1)], "row_checks": {}, "confirmation_rows": 4, "rows_of_one_confirmation": 3,
                   "reservations": 3, "reservations_of_an_order": 2, "bills_of_material_1": 2},
}


def schema(sample: str = "inventory", name: str = "sap", slashes: bool = False):
    from .schema import Column, Schema, Table
    s = Schema(schema=name)
    for table, (cols, types, _rows) in tables(sample, slashes).items():
        s.tables[table] = Table(table, [Column(c, k.lower()) for c, k in zip(cols, types)], schema=name)
    return s


def source(sample: str = "inventory", name: str = "sap", slashes: bool = False):
    """The sample's rows in an in-memory SQLite database, as a local Source."""
    import sqlite3
    from .platforms.local import Source, _sqlite_execute
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute(f"ATTACH DATABASE ':memory:' AS [{name}]")
    for table, (cols, types, rows) in tables(sample, slashes).items():
        defs = ", ".join(f"[{c}] {'TEXT' if t in ('STRING', 'TIMESTAMP', 'DATE') else t}" for c, t in zip(cols, types))
        con.execute(f"CREATE TABLE [{name}].[{table}] ({defs})")
        data = [tuple(v.isoformat() if isinstance(v, date) else v for v in r) for r in rows]
        con.executemany(f"INSERT INTO [{name}].[{table}] VALUES ({','.join('?' * len(cols))})", data)
    return Source("folder", f"Sample for the SAP module {sample} ({LABEL}; fabric_backend.sap_modules_demo)", schema(sample, name, slashes),
                  _sqlite_execute(con), "sqlite", [f"Synthetic rows from fabric_backend.sap_modules_demo: {LABEL}."], con.close)


def _one(src, sql: str):
    return next(iter(src.execute(sql)))["x"]


def _numbers(sample: str, src, slashes: bool = False) -> dict:
    """The sums and counts the documentation quotes, asked of the rows with plain SQL."""
    s, one = src.schema.schema, lambda sql: _one(src, sql)
    if sample in ("inventory", "inventory_s4"):
        t = f"[{s}].[{'MSEG' if sample == 'inventory' else 'MATDOC'}]"
        lines = "" if sample == "inventory" else " AND RECORD_TYPE = 'MDOC'"
        out = {"material_1": {
            "plain_sum": one(f"SELECT SUM(MENGE) AS x FROM {t} WHERE MATNR = '{_M1}'{lines}"),
            "signed_sum": one(f"SELECT SUM(CASE WHEN SHKZG = 'H' THEN -MENGE ELSE MENGE END) AS x FROM {t} WHERE MATNR = '{_M1}'{lines}"),
            "stock": one(f"SELECT SUM(LABST) AS x FROM [{s}].[MARD] WHERE MATNR = '{_M1}'"),
            "entered_sum": one(f"SELECT SUM(ERFMG) AS x FROM {t} WHERE MATNR = '{_M1}'{lines}")},
            "lines": one(f"SELECT COUNT(*) AS x FROM {t} WHERE 1 = 1{lines}")}
        if sample == "inventory":
            out["lines_with_a_date"] = one(f"SELECT COUNT(*) AS x FROM {t} AS l JOIN [{s}].[MKPF] AS h ON h.MANDT = l.MANDT AND h.MBLNR = l.MBLNR AND h.MJAHR = l.MJAHR")
            week = "CAST(strftime('%W', h.BUDAT) AS INTEGER) + 1"
            out["lines_per_week"] = {str(r["w"]): r["n"] for r in src.execute(
                f"SELECT {week} AS w, COUNT(*) AS n FROM {t} AS l JOIN [{s}].[MKPF] AS h ON h.MANDT = l.MANDT AND h.MBLNR = l.MBLNR AND h.MJAHR = l.MJAHR GROUP BY {week} ORDER BY 1")}
            out["stock_over_the_join"] = one(f"SELECT SUM(d.LABST) AS x FROM {t} AS l JOIN [{s}].[MARD] AS d ON d.MANDT = l.MANDT AND d.MATNR = l.MATNR "
                                             f"AND d.WERKS = l.WERKS AND d.LGORT = l.LGORT WHERE l.MATNR = '{_M1}'")
        else:
            out["rows"] = one(f"SELECT COUNT(*) AS x FROM {t}")
            out["material_1"]["signed_column"] = one(f"SELECT SUM(STOCK_QTY) AS x FROM {t} WHERE MATNR = '{_M1}'{lines}")
        return out
    if sample == "warehouse_ewm":
        c, o = (f"[{s}].[{'/SCWM/' if slashes else 'SCWM_'}ORDIM_{x}]" for x in "CO")
        hours = lambda shift: {r["h"]: r["n"] for r in src.execute(
            f"SELECT strftime('%H', CONFIRMED_AT, '{shift:+d} hours') AS h, COUNT(*) AS n FROM {c} WHERE WHO <> '' GROUP BY 1 ORDER BY 1")}
        return {"confirmed": one(f"SELECT COUNT(*) AS x FROM {c}"), "open": one(f"SELECT COUNT(*) AS x FROM {o}"),
                "material_1": {"all_confirmed": one(f"SELECT SUM(NISTM) AS x FROM {c} WHERE MATNR = '{_M1}'"),
                               "picks": one(f"SELECT SUM(NISTM) AS x FROM {c} WHERE MATNR = '{_M1}' AND WHO <> ''"),
                               "alternative_sum": one(f"SELECT SUM(NISTA) AS x FROM {c} WHERE MATNR = '{_M1}'")},
                "picks_per_hour_utc": hours(0), "picks_per_hour_warehouse": hours(WAREHOUSE_UTC_OFFSET_HOURS),
                "picks_on_14_december_utc": one(f"SELECT COUNT(*) AS x FROM {c} WHERE WHO <> '' AND date(CONFIRMED_AT) = '2026-12-14'"),
                "picks_on_14_december_warehouse": one(f"SELECT COUNT(*) AS x FROM {c} WHERE WHO <> '' AND date(CONFIRMED_AT, '{WAREHOUSE_UTC_OFFSET_HOURS:+d} hours') = '2026-12-14'")}
    return {"confirmation_rows": one(f"SELECT COUNT(*) AS x FROM [{s}].[AFRU]"),
            "rows_of_one_confirmation": one(f"SELECT COUNT(*) AS x FROM [{s}].[AFRU] WHERE RUECK = '0000500001'"),
            "reservations": one(f"SELECT COUNT(*) AS x FROM [{s}].[RESB]"),
            "reservations_of_an_order": one(f"SELECT COUNT(*) AS x FROM [{s}].[RESB] WHERE AUFNR <> ''"),
            "bills_of_material_1": one(f"SELECT COUNT(*) AS x FROM [{s}].[MAST] WHERE MATNR = '{_M1}'")}


def facts(sample: str = "inventory", slashes: bool = False) -> dict:
    """What the engine finds on one sample, measured now, with KRUSGRAPH_SAP_MODULES and KRUSGRAPH_ROW_CHECKS on for this
    run only: the plan (keys and links with their rules), validate_plan's counts, the orphans, the row checks, and the sums the
    documentation quotes."""
    from . import evidence, row_checks, sap_modules
    from .infer import plan
    before = {k: os.environ.get(k) for k in (sap_modules.FLAG, row_checks.FLAG)}
    os.environ.update({sap_modules.FLAG: "1", row_checks.FLAG: "1"})
    src = source(sample, slashes=slashes)
    try:
        p = plan(src.schema, execute=src.execute)
        v = evidence.validate(p, src.execute, max_items=200)
        rels = v["relationships"]
        checks = row_checks.check(p, src.execute) or {"findings": []}
        return {
            "sample": sample, "label": LABEL, "tables": len(src.schema.tables),
            "pack_tables": sorted((p.pack or {}).get("tables", {}).values()),
            "keys": {t: {"columns": list(k), "rule": r} for t, (k, r) in p.keys.items()},
            "keyless": list(p.keyless),
            "links": [{"source": x.source, "source_cols": list(x.source_cols), "target": x.target, "target_cols": list(x.target_cols), "rule": x.rule}
                      for x in p.relationships],
            "keys_checked": len(v["keys"]), "keys_unique": sum(1 for k in v["keys"] if str(k.get("verdict", "")).startswith("unique")),
            "links_checked": len(rels), "links_held": sum(1 for r in rels if not r.get("orphans")),
            "orphans": [{"source": r["source"], "columns": list(r["columns"]), "target": r["target"], "orphans": r["orphans"]} for r in rels if r.get("orphans")],
            "row_checks": [{"rule": f["rule"], "table": f["table"], "found": f["found"], "what": f["what"]} for f in checks["findings"]],
            "numbers": _numbers(sample, src, slashes),
        }
    finally:
        src.close()
        for k, val in before.items():
            os.environ.pop(k, None) if val is None else os.environ.__setitem__(k, val)


if __name__ == "__main__":
    import sys
    names = sys.argv[1:] or list(SAMPLES)
    print(json.dumps([facts(n) for n in names] if len(names) > 1 else facts(names[0]), indent=1, ensure_ascii=False, default=str))
