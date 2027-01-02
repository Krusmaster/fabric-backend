"""Four small synthetic samples for the SAP modules of sap_modules_more.py, not SAP data (round SAPMORE1, 2 January 2027).

    python -m fabric_backend.sap_modules_more_demo                 # what the engine finds on each sample, as JSON
    python -m fabric_backend.sap_modules_more_demo transport       # one of warehouse_wm, transport, quality_batch, finance_two

Every value is made up: plant 1000, warehouses W001 and W002, materials numbered from 1, business partners P1 to P9. No
row comes from an SAP system, an SAP customer or SAP's own demo data. The rows are written from the pack, so a run on
them shows that the engine reads tables of this shape and what the checks say, never that the pack is right about SAP.
The switch KRUSGRAPH_SAP_MODULES must be on for the pack to know the tables; facts() turns it on for its own run only.

What is planted, and EXPECTED says what each check should find:

**warehouse_wm**. Warehouse W001 runs SAP ERP Warehouse Management (LTAK, LTAP, LQUA); warehouse W002 has moved to EWM
(landed as SCWM_ORDIM_C and SCWM_ORDIM_O). Six transfer order items, three confirmed and one open warehouse task.
- the source holds both kinds of warehouse: LTAP has one row per item, moved or not, while EWM has two tables; rows of
  LTAP plus rows of SCWM_ORDIM_C is 9, which is neither all 10 moves nor the 8 that have moved something;
- one item was moved in boxes (ALTME KAR, MEINS ST): NISTA summed over material 1 is 118, the pieces moved are 228;
- one item moved 36 of 40 and one has moved nothing: asked for (256) and moved (228) are two sums;
- the items of transfer order 104 have no header in LTAK (a header the extract lost): an orphan, and an item without a date;
- two of five quants are not free to pick (BESTQ Q and S): 180 pieces of material 1 are there, 150 can be picked;
- the same stock is in MARD (Inventory Management): added to the quants it becomes 360.

**transport**. Three deliveries, two shipments, three handling units.
- delivery 80000002 is on two shipment items: four shipment items, three deliveries;
- shipment 3 has no header in VTTK: an orphan;
- a box stands on a pallet: one of five handling unit items is another handling unit, not a material;
- delivery item 80000001/10 is for 100 pieces and 84 are packed; one packed item names a delivery item that is not there;
- BRGEW is in KG on two handling units and in TO on one: the plain sum 300.5 is no weight.

**quality_batch**. Three batches, four inspection lots, stock per batch and six goods movement lines.
- batch number B001 exists for material 1 and for material 2: only the first has blocked stock;
- by the batch number alone three customers received the blocked batch; with the material two; one of them sent it back
  (a reversal is a line of its own), so one customer has it;
- the stock table (MCHB, not in the pack, read by the general rules) has a row for material 3, which is not managed in
  batches: its batch column holds a valuation type, and the link the rules propose to the batch master has one orphan;
- one lot has no usage decision yet, and one names a batch that is not in the batch master: an orphan.

**finance_two**. Four CO documents with six lines, and four credit accounts.
- an allocation is two lines, a credit on the sender and a debit on the receiver; one line is a plan version; one line
  was posted in another currency; the line of document 4 has no header: an orphan;
- partner P1 has a credit account in two segments, P2 is blocked and over its limit, P9 is no business partner: an orphan;
- the exposure of an account is one row per liability category: joined to the account, the limit repeats.
The sample writes a credit with a minus. No page read says whether your rows do: RC29 counts the credits so you can look.
"""
from __future__ import annotations

import json
import os
from datetime import date

from .sap_modules_demo import LABEL, _t

SAMPLES = ("warehouse_wm", "transport", "quality_batch", "finance_two")
_Q, _D = "DECIMAL(13,3)", "DECIMAL(15,2)"
_M1, _M2, _M3 = "000000000000000001", "000000000000000002", "000000000000000003"
_C = "100"


def _masters(*materials) -> dict:
    units = {_M1: "ST", _M2: "KG", _M3: "ST"}
    return {"MARA": _t("MANDT STRING; MATNR STRING; MEINS STRING", [(_C, m, units[m]) for m in materials]),
            "T001W": _t("MANDT STRING; WERKS STRING; NAME1 STRING", [(_C, "1000", "Demo Plant 1000")])}


def _warehouse() -> dict:
    item = (f"MANDT STRING; LGNUM STRING; TANUM STRING; TAPOS STRING; MATNR STRING; WERKS STRING; LGORT STRING; MEINS STRING; ALTME STRING; "
            f"VSOLM {_Q}; NSOLM {_Q}; VSOLA {_Q}; NSOLA {_Q}; NISTA {_Q}; VLTYP STRING; VLPLA STRING; NLTYP STRING; NLPLA STRING")
    row = lambda to, pos, m, unit, alt, asked, asked_alt, moved: (_C, "W001", f"0000000{to}", f"000{pos}", m, "1000", "0001", unit, alt,
                                                                 asked, asked, asked_alt, asked_alt, moved, "001", "A-01-01", "916", "GI-ZONE")
    task = f"MANDT STRING; LGNUM STRING; TANUM STRING; TAPOS STRING; MATNR STRING; MEINS STRING; ALTME STRING; VSOLM {_Q}; NISTM {_Q}; VSOLA {_Q}; NISTA {_Q}"
    return {**_masters(_M1, _M2),
            "LTAK": _t("MANDT STRING; LGNUM STRING; TANUM STRING; BWLVS STRING; BDATU DATE", [
                (_C, "W001", "0000000101", "601", date(2026, 12, 14)), (_C, "W001", "0000000102", "601", date(2026, 12, 15)),
                (_C, "W001", "0000000103", "601", date(2026, 12, 16))]),
            "LTAP": _t(item, [row(101, 1, _M1, "ST", "KAR", 120.0, 10.0, 10.0), row(101, 2, _M1, "ST", "ST", 60.0, 60.0, 60.0),
                              row(102, 1, _M1, "ST", "ST", 40.0, 40.0, 36.0), row(102, 2, _M2, "KG", "KG", 25.0, 25.0, 25.0),
                              row(103, 1, _M1, "ST", "ST", 24.0, 24.0, 0.0), row(104, 1, _M1, "ST", "ST", 12.0, 12.0, 12.0)]),
            "LQUA": _t(f"MANDT STRING; LGNUM STRING; LQNUM STRING; MATNR STRING; WERKS STRING; LGORT STRING; CHARG STRING; BESTQ STRING; LENUM STRING; GESME {_Q}", [
                (_C, "W001", "0000000001", _M1, "1000", "0001", "", "", "00000000000000000011", 100.0),
                (_C, "W001", "0000000002", _M1, "1000", "0001", "", "Q", "00000000000000000012", 20.0),
                (_C, "W001", "0000000003", _M1, "1000", "0001", "", "S", "00000000000000000013", 10.0),
                (_C, "W001", "0000000004", _M1, "1000", "0001", "", "", "00000000000000000014", 50.0),
                (_C, "W001", "0000000005", _M2, "1000", "0001", "", "", "00000000000000000015", 25.0)]),
            "MARD": _t(f"MANDT STRING; MATNR STRING; WERKS STRING; LGORT STRING; LABST {_Q}; INSME {_Q}; SPEME {_Q}", [
                (_C, _M1, "1000", "0001", 150.0, 20.0, 10.0), (_C, _M2, "1000", "0001", 25.0, 0.0, 0.0)]),
            "SCWM_ORDIM_C": _t(task, [(_C, "W002", "000200000001", "0001", _M1, "ST", "ST", 30.0, 30.0, 30.0, 30.0),
                                      (_C, "W002", "000200000002", "0001", _M1, "ST", "ST", 18.0, 18.0, 18.0, 18.0),
                                      (_C, "W002", "000200000003", "0001", _M2, "KG", "KG", 5.0, 5.0, 5.0, 5.0)]),
            "SCWM_ORDIM_O": _t(f"MANDT STRING; LGNUM STRING; TANUM STRING; TAPOS STRING; MATNR STRING; MEINS STRING; VSOLM {_Q}", [
                (_C, "W002", "000200000004", "0001", _M1, "ST", 6.0)])}


def _transport() -> dict:
    return {**_masters(_M1, _M2),
            "LIKP": _t("MANDT STRING; VBELN STRING; KUNNR STRING", [(_C, "0080000001", "0000001001"), (_C, "0080000002", "0000001002"), (_C, "0080000003", "0000001001")]),
            "LIPS": _t(f"MANDT STRING; VBELN STRING; POSNR STRING; MATNR STRING; WERKS STRING; LFIMG {_Q}; VRKME STRING", [
                (_C, "0080000001", "000010", _M1, "1000", 100.0, "ST"), (_C, "0080000002", "000010", _M2, "1000", 400.0, "KG"),
                (_C, "0080000003", "000010", _M1, "1000", 30.0, "ST")]),
            "VTTK": _t("MANDT STRING; TKNUM STRING", [(_C, "0000000001"), (_C, "0000000002")]),
            "VTTP": _t("MANDT STRING; TKNUM STRING; TPNUM STRING; VBELN STRING", [
                (_C, "0000000001", "0001", "0080000001"), (_C, "0000000001", "0002", "0080000002"),
                (_C, "0000000002", "0001", "0080000002"), (_C, "0000000003", "0001", "0080000003")]),
            "VEKP": _t(f"MANDT STRING; VENUM STRING; EXIDV STRING; VHILM STRING; BRGEW {_Q}; TARAG {_Q}; GEWEI STRING", [
                (_C, "0000000001", "00000000001000000011", "PALLET", 260.0, 20.0, "KG"), (_C, "0000000002", "00000000001000000012", "BOX", 40.0, 2.0, "KG"),
                (_C, "0000000003", "00000000001000000013", "PALLET", 0.5, 0.02, "TO")]),
            "VEPO": _t(f"MANDT STRING; VENUM STRING; VEPOS STRING; VBELN STRING; POSNR STRING; MATNR STRING; WERKS STRING; CHARG STRING; VEMNG {_Q}; VEMEH STRING; UNVEL STRING", [
                (_C, "0000000001", "000001", "0080000001", "000010", _M1, "1000", "", 60.0, "ST", ""),
                (_C, "0000000001", "000002", "", "", "", "", "", 0.0, "", "0000000002"),
                (_C, "0000000002", "000001", "0080000001", "000010", _M1, "1000", "", 24.0, "ST", ""),
                (_C, "0000000003", "000001", "0080000002", "000010", _M2, "1000", "", 400.0, "KG", ""),
                (_C, "0000000003", "000002", "0080000009", "000010", _M1, "1000", "", 12.0, "ST", "")])}


def _quality() -> dict:
    move = lambda doc, line, kind, m, batch, side, qty, unit, customer: (_C, f"49000000{doc:02d}", "2026", f"000{line}", kind, m, "1000", "0001", batch, side, qty, unit, customer)
    return {**_masters(_M1, _M2, _M3),
            "MCHA": _t("MANDT STRING; MATNR STRING; WERKS STRING; CHARG STRING; VFDAT DATE; LIFNR STRING", [
                (_C, _M1, "1000", "B001", date(2027, 6, 30), "0000002001"), (_C, _M1, "1000", "B002", date(2027, 9, 30), "0000002001"),
                (_C, _M2, "1000", "B001", date(2027, 3, 31), "0000002002")]),
            "QALS": _t(f"MANDT STRING; PRUEFLOS STRING; MATNR STRING; WERK STRING; CHARG STRING; LMENGEIST {_Q}; MENGENEINH STRING; VCODE STRING; "
                       "MBLNR STRING; MJAHR STRING", [                    # SAPMORE2: the goods receipt a lot was made for
                (_C, "010000000001", _M1, "1000", "B001", 90.0, "ST", "R", "4900000001", "2026"), (_C, "010000000002", _M1, "1000", "B002", 80.0, "ST", "A", "", ""),
                (_C, "010000000003", _M2, "1000", "B001", 25.0, "KG", "", "", ""), (_C, "010000000004", _M1, "1000", "B009", 10.0, "ST", "A", "", "")]),
            "MCHB": _t(f"MANDT STRING; MATNR STRING; WERKS STRING; LGORT STRING; CHARG STRING; CLABS {_Q}; CINSM {_Q}; CSPEM {_Q}", [
                (_C, _M1, "1000", "0001", "B001", 0.0, 0.0, 40.0), (_C, _M1, "1000", "0001", "B002", 80.0, 0.0, 0.0),
                (_C, _M2, "1000", "0001", "B001", 0.0, 25.0, 0.0), (_C, _M3, "1000", "0001", "VT01", 15.0, 0.0, 0.0)]),
            "MKPF": _t("MANDT STRING; MBLNR STRING; MJAHR STRING; BUDAT DATE", [(_C, f"49000000{d:02d}", "2026", date(2026, 12, 10 + d)) for d in range(1, 6)]),
            "MSEG": _t(f"MANDT STRING; MBLNR STRING; MJAHR STRING; ZEILE STRING; BWART STRING; MATNR STRING; WERKS STRING; LGORT STRING; CHARG STRING; SHKZG STRING; MENGE {_Q}; MEINS STRING; KUNNR STRING", [
                move(1, 1, "101", _M1, "B001", "S", 90.0, "ST", ""), move(2, 1, "601", _M1, "B001", "H", 30.0, "ST", "0000001001"),
                move(3, 1, "601", _M1, "B001", "H", 20.0, "ST", "0000001002"), move(4, 1, "602", _M1, "B001", "S", 20.0, "ST", "0000001002"),
                move(5, 1, "601", _M2, "B001", "H", 10.0, "KG", "0000001003"), move(5, 2, "601", _M1, "B002", "H", 5.0, "ST", "0000001003")])}


def _finance() -> dict:
    ks, order = lambda n: f"KS1000{n:010d}", "OR000000400001"
    line = lambda doc, row, obj, version, side, value, obj_cur, tx, tx_cur: (_C, "1000", f"01000000{doc:02d}", f"00{row}", obj, "0000400000", version, side, value, value, obj_cur, tx, tx_cur)
    return {"TKA01": _t("MANDT STRING; KOKRS STRING; WAERS STRING", [(_C, "1000", "EUR")]),
            "COBK": _t("MANDT STRING; KOKRS STRING; BELNR STRING; BUDAT DATE", [(_C, "1000", f"01000000{d:02d}", date(2026, 12, 10 + d)) for d in (1, 2, 3)]),
            "COEP": _t(f"MANDT STRING; KOKRS STRING; BELNR STRING; BUZEI STRING; OBJNR STRING; KSTAR STRING; VERSN STRING; BEKNZ STRING; WKGBTR {_D}; WOGBTR {_D}; OWAER STRING; WTGBTR {_D}; TWAER STRING", [
                line(1, 1, ks(4711), "000", "S", 1000.0, "EUR", 1000.0, "EUR"), line(2, 1, ks(4711), "000", "H", -300.0, "EUR", -300.0, "EUR"),
                line(2, 2, ks(4712), "000", "S", 300.0, "EUR", 300.0, "EUR"), line(3, 1, order, "000", "S", 500.0, "EUR", 5500.0, "SEK"),
                line(3, 2, ks(4711), "001", "S", 900.0, "EUR", 900.0, "EUR"), line(4, 1, ks(4712), "000", "S", 200.0, "EUR", 200.0, "EUR")]),
            "BUT000": _t("CLIENT STRING; PARTNER STRING; TYPE STRING", [(_C, "P1", "2"), (_C, "P2", "2"), (_C, "P3", "2")]),
            "UKMBP_CMS_SGM": _t(f"CLIENT STRING; PARTNER STRING; CREDIT_SGMNT STRING; CREDIT_LIMIT {_D}; XBLOCKED STRING", [
                (_C, "P1", "0000", 10000.0, ""), (_C, "P1", "1000", 5000.0, ""), (_C, "P2", "0000", 8000.0, "X"), (_C, "P9", "0000", 1000.0, "")]),
            "UKM_TOTALS": _t(f"CLIENT STRING; PARTNER STRING; CREDIT_SGMNT STRING; COMM_TYP STRING; AMOUNT {_D}; CURRENCY STRING", [
                (_C, "P1", "0000", "100", 4000.0, "EUR"), (_C, "P1", "0000", "200", 3000.0, "EUR"), (_C, "P1", "0000", "500", 2500.0, "EUR"),
                (_C, "P1", "1000", "200", 1000.0, "EUR"), (_C, "P2", "0000", "200", 9000.0, "EUR")])}


def tables(sample: str = "warehouse_wm") -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """{table: (columns, Spark types, rows)} of one sample."""
    if sample not in SAMPLES:
        raise ValueError(f"unknown sample {sample!r}; one of {', '.join(SAMPLES)}")
    return {"warehouse_wm": _warehouse, "transport": _transport, "quality_batch": _quality, "finance_two": _finance}[sample]()


# What the checks should find on these rows; tests/test_sapmore1_modules.py compares the engine's answer with this.
EXPECTED = {
    "warehouse_wm": {"tables": 8, "orphans": [("LTAP", "LTAK", 1)], "row_checks": {"RC23": 1, "RC24": 2, "RC25": 2}, "warehouse": "both",
                     "numbers": {"items": 6, "items_with_a_date": 5, "items_that_moved_nothing": 1, "tasks_confirmed": 3, "tasks_open": 1,
                                 "moves_all": 10, "moves_done": 8, "rows_of_the_two_main_tables": 9,
                                 "material_1": {"asked_for": 256.0, "moved_alternative_sum": 118.0, "moved": 228.0, "moved_both_warehouses": 276.0,
                                                "in_the_bins": 180.0, "free_to_pick": 150.0, "bins_plus_inventory": 360.0},
                                 "quants": 5, "materials_in_quants": 2}},
    "transport": {"tables": 8, "orphans": [("VTTP", "VTTK", 1), ("VEPO", "LIPS", 1)], "row_checks": {"RC26": 1, "RC27": 1},
                  "numbers": {"deliveries": 3, "shipment_items": 4, "shipments": 2, "deliveries_on_shipment_items": 3,
                              "handling_units": 3, "handling_unit_items": 5, "items_with_a_material": 4,
                              "item_80000001_10": {"delivered": 100.0, "packed": 84.0}, "weight_plain_sum": 300.5, "weight_units": 2}},
    "quality_batch": {"tables": 7, "orphans": [("QALS", "MCHA", 1), ("MCHB", "MCHA", 1)], "row_checks": {"RC7": 4, "RC28": 1},
                      "numbers": {"batches": 3, "batch_rows_in_the_stock_table": 4, "batches_with_blocked_stock": 1,
                                  "customers_by_batch_number": 3, "customers_by_batch": 2, "customers_who_have_it": 1,
                                  "lots": 4, "lots_decided": 3}},
    "finance_two": {"tables": 6, "orphans": [("COEP", "COBK", 1), ("UKMBP_CMS_SGM", "BUT000", 1)], "row_checks": {"RC29": 1, "RC30": 1, "RC31": 1, "RC32": 1},
                    "numbers": {"lines": 6, "all_rows": 2600.0, "actual_version": 1700.0, "actual_without_sign": 2300.0, "cost_center_4711": 700.0,
                                "transaction_amounts_plain": 6700.0, "credit_accounts": 4, "limits_of_p1": 15000.0,
                                "p1_segment_0000": {"limit": 10000.0, "exposure": 9500.0, "left": 500.0, "limit_over_the_join": 30000.0},
                                "accounts_over_the_limit": 1}},
}


def schema(sample: str = "warehouse_wm", name: str = "sap"):
    from .schema import Column, Schema, Table
    s = Schema(schema=name)
    for table, (cols, types, _rows) in tables(sample).items():
        s.tables[table] = Table(table, [Column(c, k.lower()) for c, k in zip(cols, types)], schema=name)
    return s


def source(sample: str = "warehouse_wm", name: str = "sap"):
    """The sample's rows in an in-memory SQLite database, as a local Source."""
    import sqlite3
    from .platforms.local import Source, _sqlite_execute
    con = sqlite3.connect(":memory:", check_same_thread=False)
    con.execute(f"ATTACH DATABASE ':memory:' AS [{name}]")
    for table, (cols, types, rows) in tables(sample).items():
        defs = ", ".join(f"[{c}] {'TEXT' if t in ('STRING', 'TIMESTAMP', 'DATE') else t}" for c, t in zip(cols, types))
        con.execute(f"CREATE TABLE [{name}].[{table}] ({defs})")
        data = [tuple(v.isoformat() if isinstance(v, date) else v for v in r) for r in rows]
        con.executemany(f"INSERT INTO [{name}].[{table}] VALUES ({','.join('?' * len(cols))})", data)
    return Source("folder", f"Sample for the SAP module {sample} ({LABEL}; fabric_backend.sap_modules_more_demo)", schema(sample, name),
                  _sqlite_execute(con), "sqlite", [f"Synthetic rows from fabric_backend.sap_modules_more_demo: {LABEL}."], con.close)


def _numbers(sample: str, src) -> dict:
    """The sums and counts the documentation quotes, asked of the rows with plain SQL."""
    s = src.schema.schema
    one = lambda sql: next(iter(src.execute(sql.replace("{s}", f"[{s}]"))))["x"]
    if sample == "warehouse_wm":
        m1 = f"MATNR = '{_M1}'"
        moved = f"(SELECT SUM(NISTA * VSOLM / VSOLA) FROM {{s}}.[LTAP] WHERE {m1})"          # the moved quantity in the base unit
        return {"items": one("SELECT COUNT(*) AS x FROM {s}.[LTAP]"),
                "items_with_a_date": one("SELECT COUNT(*) AS x FROM {s}.[LTAP] AS i JOIN {s}.[LTAK] AS h ON h.MANDT = i.MANDT AND h.LGNUM = i.LGNUM AND h.TANUM = i.TANUM"),
                "items_that_moved_nothing": one("SELECT COUNT(*) AS x FROM {s}.[LTAP] WHERE NISTA = 0"),
                "tasks_confirmed": one("SELECT COUNT(*) AS x FROM {s}.[SCWM_ORDIM_C]"), "tasks_open": one("SELECT COUNT(*) AS x FROM {s}.[SCWM_ORDIM_O]"),
                "moves_all": one("SELECT (SELECT COUNT(*) FROM {s}.[LTAP]) + (SELECT COUNT(*) FROM {s}.[SCWM_ORDIM_C]) + (SELECT COUNT(*) FROM {s}.[SCWM_ORDIM_O]) AS x"),
                "moves_done": one("SELECT (SELECT COUNT(*) FROM {s}.[LTAP] WHERE NISTA <> 0) + (SELECT COUNT(*) FROM {s}.[SCWM_ORDIM_C]) AS x"),
                "rows_of_the_two_main_tables": one("SELECT (SELECT COUNT(*) FROM {s}.[LTAP]) + (SELECT COUNT(*) FROM {s}.[SCWM_ORDIM_C]) AS x"),
                "material_1": {"asked_for": one(f"SELECT SUM(VSOLM) AS x FROM {{s}}.[LTAP] WHERE {m1}"),
                               "moved_alternative_sum": one(f"SELECT SUM(NISTA) AS x FROM {{s}}.[LTAP] WHERE {m1}"), "moved": one(f"SELECT {moved} AS x"),
                               "moved_both_warehouses": one(f"SELECT {moved} + (SELECT SUM(NISTM) FROM {{s}}.[SCWM_ORDIM_C] WHERE {m1}) AS x"),
                               "in_the_bins": one(f"SELECT SUM(GESME) AS x FROM {{s}}.[LQUA] WHERE {m1}"),
                               "free_to_pick": one(f"SELECT SUM(GESME) AS x FROM {{s}}.[LQUA] WHERE {m1} AND BESTQ = ''"),
                               "bins_plus_inventory": one(f"SELECT (SELECT SUM(GESME) FROM {{s}}.[LQUA] WHERE {m1}) + (SELECT SUM(LABST + INSME + SPEME) FROM {{s}}.[MARD] WHERE {m1}) AS x")},
                "quants": one("SELECT COUNT(*) AS x FROM {s}.[LQUA]"), "materials_in_quants": one("SELECT COUNT(DISTINCT MATNR) AS x FROM {s}.[LQUA]")}
    if sample == "transport":
        item = "VBELN = '0080000001' AND POSNR = '000010'"
        return {"deliveries": one("SELECT COUNT(*) AS x FROM {s}.[LIKP]"), "shipment_items": one("SELECT COUNT(*) AS x FROM {s}.[VTTP]"),
                "shipments": one("SELECT COUNT(*) AS x FROM {s}.[VTTK]"), "deliveries_on_shipment_items": one("SELECT COUNT(DISTINCT VBELN) AS x FROM {s}.[VTTP]"),
                "handling_units": one("SELECT COUNT(*) AS x FROM {s}.[VEKP]"), "handling_unit_items": one("SELECT COUNT(*) AS x FROM {s}.[VEPO]"),
                "items_with_a_material": one("SELECT COUNT(*) AS x FROM {s}.[VEPO] WHERE MATNR <> ''"),
                "item_80000001_10": {"delivered": one(f"SELECT SUM(LFIMG) AS x FROM {{s}}.[LIPS] WHERE {item}"), "packed": one(f"SELECT SUM(VEMNG) AS x FROM {{s}}.[VEPO] WHERE {item}")},
                "weight_plain_sum": one("SELECT SUM(BRGEW) AS x FROM {s}.[VEKP]"), "weight_units": one("SELECT COUNT(DISTINCT GEWEI) AS x FROM {s}.[VEKP]")}
    if sample == "quality_batch":
        blocked = "SELECT MATNR, WERKS, CHARG FROM {s}.[MCHB] WHERE CSPEM > 0"
        return {"batches": one("SELECT COUNT(*) AS x FROM {s}.[MCHA]"), "batch_rows_in_the_stock_table": one("SELECT COUNT(*) AS x FROM {s}.[MCHB]"),
                "batches_with_blocked_stock": one(f"SELECT COUNT(*) AS x FROM ({blocked}) AS b"),
                "customers_by_batch_number": one(f"SELECT COUNT(DISTINCT l.KUNNR) AS x FROM {{s}}.[MSEG] AS l JOIN ({blocked}) AS b ON b.CHARG = l.CHARG WHERE l.KUNNR <> ''"),
                "customers_by_batch": one(f"SELECT COUNT(DISTINCT l.KUNNR) AS x FROM {{s}}.[MSEG] AS l JOIN ({blocked}) AS b ON b.CHARG = l.CHARG AND b.MATNR = l.MATNR "
                                          "AND b.WERKS = l.WERKS WHERE l.KUNNR <> ''"),
                "customers_who_have_it": one(f"SELECT COUNT(*) AS x FROM (SELECT l.KUNNR FROM {{s}}.[MSEG] AS l JOIN ({blocked}) AS b ON b.CHARG = l.CHARG AND b.MATNR = l.MATNR "
                                             "AND b.WERKS = l.WERKS WHERE l.KUNNR <> '' GROUP BY l.KUNNR HAVING SUM(CASE WHEN l.SHKZG = 'H' THEN l.MENGE ELSE -l.MENGE END) > 0) AS c"),
                "lots": one("SELECT COUNT(*) AS x FROM {s}.[QALS]"), "lots_decided": one("SELECT COUNT(*) AS x FROM {s}.[QALS] WHERE VCODE <> ''")}
    acct = "PARTNER = 'P1' AND CREDIT_SGMNT = '0000'"
    limit, exposure = f"(SELECT SUM(CREDIT_LIMIT) FROM {{s}}.[UKMBP_CMS_SGM] WHERE {acct})", f"(SELECT SUM(AMOUNT) FROM {{s}}.[UKM_TOTALS] WHERE {acct})"
    return {"lines": one("SELECT COUNT(*) AS x FROM {s}.[COEP]"), "all_rows": one("SELECT SUM(WKGBTR) AS x FROM {s}.[COEP]"),
            "actual_version": one("SELECT SUM(WKGBTR) AS x FROM {s}.[COEP] WHERE VERSN = '000'"),
            "actual_without_sign": one("SELECT SUM(ABS(WKGBTR)) AS x FROM {s}.[COEP] WHERE VERSN = '000'"),
            "cost_center_4711": one("SELECT SUM(WKGBTR) AS x FROM {s}.[COEP] WHERE VERSN = '000' AND OBJNR = 'KS10000000004711'"),
            "transaction_amounts_plain": one("SELECT SUM(WTGBTR) AS x FROM {s}.[COEP] WHERE VERSN = '000'"),
            "credit_accounts": one("SELECT COUNT(*) AS x FROM {s}.[UKMBP_CMS_SGM]"),
            "limits_of_p1": one("SELECT SUM(CREDIT_LIMIT) AS x FROM {s}.[UKMBP_CMS_SGM] WHERE PARTNER = 'P1'"),
            "p1_segment_0000": {"limit": one(f"SELECT {limit} AS x"), "exposure": one(f"SELECT {exposure} AS x"), "left": one(f"SELECT {limit} - {exposure} AS x"),
                                "limit_over_the_join": one("SELECT SUM(a.CREDIT_LIMIT) AS x FROM {s}.[UKMBP_CMS_SGM] AS a JOIN {s}.[UKM_TOTALS] AS t ON t.CLIENT = a.CLIENT "
                                                           "AND t.PARTNER = a.PARTNER AND t.CREDIT_SGMNT = a.CREDIT_SGMNT WHERE a.PARTNER = 'P1' AND a.CREDIT_SGMNT = '0000'")},
            "accounts_over_the_limit": one("SELECT COUNT(*) AS x FROM {s}.[UKMBP_CMS_SGM] AS a WHERE a.CREDIT_LIMIT < (SELECT SUM(t.AMOUNT) FROM {s}.[UKM_TOTALS] AS t "
                                           "WHERE t.CLIENT = a.CLIENT AND t.PARTNER = a.PARTNER AND t.CREDIT_SGMNT = a.CREDIT_SGMNT)")}


def facts(sample: str = "warehouse_wm") -> dict:
    """What the engine finds on one sample, measured now, with KRUSGRAPH_SAP_MODULES and KRUSGRAPH_ROW_CHECKS on for this
    run only: the plan (keys and links with their rules), validate_plan's counts, the orphans, the row checks, which
    warehouse the source uses, and the sums the documentation quotes."""
    from . import evidence, row_checks, sap_modules, sap_modules_more
    from .infer import plan
    before = {k: os.environ.get(k) for k in (sap_modules.FLAG, row_checks.FLAG)}
    os.environ.update({sap_modules.FLAG: "1", row_checks.FLAG: "1"})
    src = source(sample)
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
            "warehouse": sap_modules_more.warehouse(src.schema.tables),
            "numbers": _numbers(sample, src),
        }
    finally:
        src.close()
        for k, val in before.items():
            os.environ.pop(k, None) if val is None else os.environ.__setitem__(k, val)


if __name__ == "__main__":
    import sys
    names = sys.argv[1:] or list(SAMPLES)
    print(json.dumps([facts(n) for n in names] if len(names) > 1 else facts(names[0]), indent=1, ensure_ascii=False, default=str))
