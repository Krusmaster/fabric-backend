"""Three small synthetic samples for the SAP modules of sap_modules_more2.py, not SAP data (round SAPMORE2, 2 January 2027).

    python -m fabric_backend.sap_modules_more2_demo                 # what the engine finds on each sample, as JSON
    python -m fabric_backend.sap_modules_more2_demo planning        # one of projects, planning, foreign_trade

Every value is made up: plant 1000, company code 1000, materials numbered from 1, projects P-100 to P-400, today is
15 January 2027. No row comes from an SAP system, an SAP customer or SAP's own demo data, and no row names a person. The
rows are written from the pack, so a run on them shows that the engine reads tables of this shape and what the checks
say, never that the pack is right about SAP. The switch KRUSGRAPH_SAP_MODULES must be on for the pack to know the
tables; facts() turns it on for its own run only.

What is planted, and EXPECTED says what each check should find:

**projects**. Four projects, seven WBS elements, five orders (three of them networks) with four operations, and eight
cost lines.
- two projects have a planned finish before today; one of them has all its work finished, so one is late; a third has
  no planned finish at all and cannot be late against a date;
- cost lines on the WBS elements of project P-100 sum to 1500; the network that hangs on one of them carries 700 more
  under its own object number: 2200 is booked on the project;
- one cost line is a plan version; two lines are on a cost center and belong to no project: the plain sum of the table
  is 12550;
- a join of the visible project number to the internal one finds nothing;
- one WBS element is statistical, two are not account assignment elements; one order names a WBS element that is not
  there: an orphan.

**planning**. Eight requisition items and five purchase order items.
- 400 pieces are asked for on all rows; 40 of them on a deleted item; 150 are ordered; one item is closed with 10 of 50
  ordered, so 40 were given up: 170 pieces are still waiting, on three items;
- the items that no purchase order was made from (status N or A) are two of those three, with 140 pieces: the item
  ordered in part is missing;
- one item was ordered with two purchase orders and names one of them; one item has the status A (an RFQ, no order);
- one requisition names a purchase order item that is not there, and one purchase order item names a requisition item
  that is not there: two orphans.

**foreign_trade**. Five deliveries, two billing documents, five foreign trade headers with seven items.
- four deliveries go abroad; one of them has an item without a commodity code, and the same material has no code in
  the material master of the plant either; one has no statistical value yet, because it is not invoiced;
- delivery 80000001 and its invoice carry different foreign trade numbers: its goods are in the item table twice, and
  the plain sum of statistical values is 3700 where 2500 was shipped and invoiced;
- one header is not complete; one delivery names foreign trade data that are not there: an orphan.
"""
from __future__ import annotations

import json
import os
from datetime import date

from .sap_modules_demo import LABEL, _t

SAMPLES = ("projects", "planning", "foreign_trade")
TODAY = "2027-01-15"
_Q, _D = "DECIMAL(13,3)", "DECIMAL(15,2)"
_M1, _M2, _M3 = "000000000000000001", "000000000000000002", "000000000000000003"
_C = "100"


def _orgs() -> dict:
    return {"T001": _t("MANDT STRING; BUKRS STRING; WAERS STRING", [(_C, "1000", "EUR")]),
            "T001W": _t("MANDT STRING; WERKS STRING; NAME1 STRING", [(_C, "1000", "Demo Plant 1000")])}


def _projects() -> dict:
    pr, nv, order = lambda n: f"PR{n:08d}", lambda n: f"NV{n:010d}", lambda n: f"0000{n}"
    wbs = lambda n, posid, project, level, plan, book, bill, stat: (_C, f"{n:08d}", posid, f"{project:08d}", pr(n), level, plan, book, bill, stat, "1000", "1000", "1000")
    line = lambda doc, row, obj, version, value: (_C, "1000", f"02000000{doc:02d}", f"00{row}", obj, "0000400000", version, "S", value, value, "EUR", value, "EUR")
    op = lambda plan, n, latest, finish: (_C, f"{plan:010d}", f"{n:08d}", 1.0, "ST", latest, finish)
    return {**_orgs(),
            "TKA01": _t("MANDT STRING; KOKRS STRING; WAERS STRING", [(_C, "1000", "EUR")]),
            "PROJ": _t("MANDT STRING; PSPNR STRING; PSPID STRING; POST1 STRING; VBUKR STRING; PLFAZ DATE; PLSEZ DATE", [
                (_C, "00000100", "P-100", "New packing line", "1000", date(2026, 6, 1), date(2026, 12, 31)),
                (_C, "00000200", "P-200", "Warehouse roof", "1000", date(2026, 9, 1), date(2027, 6, 30)),
                (_C, "00000300", "P-300", "Early studies", "1000", date(2026, 10, 1), None),
                (_C, "00000400", "P-400", "Loading dock", "1000", date(2026, 3, 1), date(2026, 11, 30))]),
            "PRPS": _t("MANDT STRING; PSPNR STRING; POSID STRING; PSPHI STRING; OBJNR STRING; STUFE STRING; PLAKZ STRING; BELKZ STRING; FAKKZ STRING; "
                       "XSTAT STRING; PBUKR STRING; PKOKR STRING; WERKS STRING", [
                wbs(1001, "P-100", 100, "1", "X", "", "", ""), wbs(1002, "P-100-1", 100, "2", "X", "X", "", ""), wbs(1003, "P-100-2", 100, "2", "X", "X", "X", ""),
                wbs(1004, "P-100-9", 100, "2", "", "X", "", "X"), wbs(2001, "P-200", 200, "1", "X", "X", "", ""), wbs(3001, "P-300", 300, "1", "X", "", "", ""),
                wbs(4001, "P-400", 400, "1", "X", "X", "X", "")]),
            "AUFK": _t("MANDT STRING; AUFNR STRING; AUTYP STRING; OBJNR STRING; PSPEL STRING; WERKS STRING", [
                (_C, order(90001), "20", nv(90001), "00001002", "1000"), (_C, order(90002), "20", nv(90002), "00002001", "1000"),
                (_C, order(90003), "20", nv(90003), "00004001", "1000"), (_C, order(70001), "10", "OR000000070001", "", "1000"),
                (_C, order(90004), "20", nv(90004), "00009999", "1000")]),
            "AFKO": _t("MANDT STRING; AUFNR STRING; AUFPL STRING; GLTRP DATE", [
                (_C, order(90001), "0000000901", date(2026, 12, 20)), (_C, order(90002), "0000000902", date(2027, 6, 15)),
                (_C, order(90003), "0000000903", date(2026, 11, 25)), (_C, order(70001), "0000000701", date(2027, 1, 20)),
                (_C, order(90004), "0000000904", date(2027, 3, 1))]),
            "AFVC": _t("MANDT STRING; AUFPL STRING; APLZL STRING; VORNR STRING; WERKS STRING", [
                (_C, "0000000901", "00000001", "0010", "1000"), (_C, "0000000901", "00000002", "0020", "1000"),
                (_C, "0000000902", "00000001", "0010", "1000"), (_C, "0000000903", "00000001", "0010", "1000")]),
            "AFVV": _t(f"MANDT STRING; AUFPL STRING; APLZL STRING; MGVRG {_Q}; MEINH STRING; SSEDD DATE; IEDD DATE", [
                op(901, 1, date(2026, 11, 30), date(2026, 12, 2)), op(901, 2, date(2026, 12, 20), None),
                op(902, 1, date(2027, 6, 15), None), op(903, 1, date(2026, 11, 25), date(2026, 11, 24))]),
            "COBK": _t("MANDT STRING; KOKRS STRING; BELNR STRING; BUDAT DATE", [(_C, "1000", f"02000000{d:02d}", date(2026, 12, d)) for d in range(1, 9)]),
            "COEP": _t(f"MANDT STRING; KOKRS STRING; BELNR STRING; BUZEI STRING; OBJNR STRING; KSTAR STRING; VERSN STRING; BEKNZ STRING; WKGBTR {_D}; "
                       f"WOGBTR {_D}; OWAER STRING; WTGBTR {_D}; TWAER STRING", [
                line(1, 1, pr(1002), "000", 1000.0), line(2, 1, pr(1003), "000", 500.0), line(3, 1, nv(90001), "000", 700.0),
                line(4, 1, pr(2001), "000", 300.0), line(5, 1, pr(4001), "000", 4000.0), line(6, 1, pr(1002), "001", 5000.0),
                line(7, 1, "KS10000000004711", "000", 250.0), line(8, 1, "KS10000000004712", "000", 800.0)])}


def _planning() -> dict:
    item = lambda n, pos, m, asked, ordered, status, deleted, closed, made, po, po_item: (
        _C, f"00100000{n:02d}", f"000{pos}", m, "1000", asked, ordered, "ST", status, deleted, closed, made, po, po_item,
        date(2026, 12, n), date(2027, 1, 10 + n))
    po = lambda n, pos, m, qty, req, req_item: (_C, f"45000000{n:02d}", f"000{pos}", m, "1000", qty, "ST", req, req_item)
    return {**_orgs(),
            "MARA": _t("MANDT STRING; MATNR STRING; MEINS STRING", [(_C, m, "ST") for m in (_M1, _M2)]),
            "EKKO": _t("MANDT STRING; EBELN STRING; BUKRS STRING; BSART STRING", [(_C, f"45000000{n:02d}", "1000", "NB") for n in (1, 2, 3, 4, 5)]),
            "EBAN": _t(f"MANDT STRING; BANFN STRING; BNFPO STRING; MATNR STRING; WERKS STRING; MENGE {_Q}; BSMNG {_Q}; BMEIN STRING; STATU STRING; LOEKZ STRING; "
                       "EBAKZ STRING; ESTKZ STRING; EBELN STRING; EBELP STRING; BADAT DATE; LFDAT DATE", [
                item(1, 10, _M1, 100.0, 100.0, "B", "", "", "B", "4500000001", "00010"),
                item(2, 10, _M1, 60.0, 30.0, "B", "", "", "B", "4500000002", "00010"),          # ordered in part
                item(3, 10, _M2, 80.0, 0.0, "N", "", "", "R", "", ""),
                item(4, 10, _M2, 40.0, 0.0, "N", "X", "", "R", "", ""),                         # deleted
                item(5, 10, _M1, 50.0, 10.0, "B", "", "X", "B", "4500000003", "00010"),         # closed short
                item(6, 10, _M2, 60.0, 0.0, "A", "", "", "B", "", ""),                          # an RFQ, no order
                item(7, 10, _M1, 10.0, 10.0, "B", "", "", "B", "4500000005", "00010"),          # two purchase orders, the row names the last
                item(8, 10, _M2, 0.0, 0.0, "B", "", "", "B", "4500000099", "00010")]),          # names an order item that is not there
            "EKPO": _t(f"MANDT STRING; EBELN STRING; EBELP STRING; MATNR STRING; WERKS STRING; MENGE {_Q}; MEINS STRING; BANFN STRING; BNFPO STRING", [
                po(1, 10, _M1, 100.0, "0010000001", "00010"), po(2, 10, _M1, 30.0, "0010000002", "00010"), po(3, 10, _M1, 10.0, "0010000005", "00010"),
                po(4, 10, _M1, 6.0, "0010000007", "00010"), po(5, 10, _M1, 4.0, "0010000007", "00010"), po(5, 20, _M2, 25.0, "0010000077", "00010"),
                po(4, 20, _M2, 12.0, "", "")])}


def _foreign_trade() -> dict:
    head = lambda n, done, kind: (_C, f"00000005{n:02d}", "SE", done, kind, "EUR")
    item = lambda n, pos, code, origin, value: (_C, f"00000005{n:02d}", f"0000{pos}", code, origin, "SE", value)
    return {**_orgs(),
            "MARA": _t("MANDT STRING; MATNR STRING; MEINS STRING", [(_C, m, "ST") for m in (_M1, _M2, _M3)]),
            "MARC": _t("MANDT STRING; MATNR STRING; WERKS STRING; STAWN STRING", [(_C, _M1, "1000", "84224000"), (_C, _M2, "1000", "39231090"), (_C, _M3, "1000", "")]),
            "KNA1": _t("MANDT STRING; KUNNR STRING; LAND1 STRING", [(_C, "0000001001", "NO"), (_C, "0000001002", "US"), (_C, "0000001003", "SE")]),
            "LIKP": _t("MANDT STRING; VBELN STRING; KUNNR STRING; EXNUM STRING; WADAT_IST DATE", [
                (_C, "0080000001", "0000001001", "0000000501", date(2026, 12, 10)), (_C, "0080000002", "0000001002", "0000000502", date(2026, 12, 12)),
                (_C, "0080000003", "0000001003", "", date(2026, 12, 14)), (_C, "0080000004", "0000001001", "0000000503", date(2026, 12, 18)),
                (_C, "0080000005", "0000001002", "0000000599", date(2026, 12, 19))]),
            "LIPS": _t(f"MANDT STRING; VBELN STRING; POSNR STRING; MATNR STRING; WERKS STRING; LFIMG {_Q}; VRKME STRING", [
                (_C, "0080000001", "000010", _M1, "1000", 10.0, "ST"), (_C, "0080000001", "000020", _M2, "1000", 40.0, "ST"),
                (_C, "0080000002", "000010", _M1, "1000", 5.0, "ST"), (_C, "0080000002", "000020", _M3, "1000", 8.0, "ST"),
                (_C, "0080000003", "000010", _M2, "1000", 20.0, "ST"), (_C, "0080000004", "000010", _M1, "1000", 3.0, "ST"),
                (_C, "0080000005", "000010", _M2, "1000", 6.0, "ST")]),
            "VBRK": _t(f"MANDT STRING; VBELN STRING; FKART STRING; WAERK STRING; NETWR {_D}; EXNUM STRING", [
                (_C, "0090000001", "F2", "EUR", 1200.0, "0000000504"), (_C, "0090000002", "F2", "EUR", 1300.0, "0000000502")]),
            "EIKP": _t("MANDT STRING; EXNUM STRING; ALAND STRING; AUSOK STRING; AHBAS STRING; GRWCU STRING", [
                head(1, "X", "2LI"), head(2, "", "2LI"), head(3, "X", "2LI"), head(4, "X", "2FA"), head(5, "X", "1BE")]),
            "EIPO": _t(f"MANDT STRING; EXNUM STRING; EXPOS STRING; STAWN STRING; HERKL STRING; VERLD STRING; GRWRT {_D}", [
                item(1, 10, "84224000", "SE", 800.0), item(1, 20, "39231090", "SE", 400.0),
                item(2, 10, "84224000", "SE", 900.0), item(2, 20, "", "SE", 400.0),           # no commodity code
                item(3, 10, "84224000", "SE", 0.0),                                           # not invoiced yet
                item(4, 10, "84224000", "SE", 800.0), item(4, 20, "39231090", "SE", 400.0)])}   # the invoice's own copy of delivery 80000001


def tables(sample: str = "projects") -> dict[str, tuple[list[str], list[str], list[tuple]]]:
    """{table: (columns, Spark types, rows)} of one sample."""
    if sample not in SAMPLES:
        raise ValueError(f"unknown sample {sample!r}; one of {', '.join(SAMPLES)}")
    return {"projects": _projects, "planning": _planning, "foreign_trade": _foreign_trade}[sample]()


# What the checks should find on these rows; tests/test_sapmore2_modules.py compares the engine's answer with this.
EXPECTED = {
    "projects": {"tables": 11, "orphans": [("AUFK", "PRPS", 1)], "row_checks": {"RC13": 4, "RC17": 2, "RC33": 1, "RC34": 2, "RC35": 1},
                 "numbers": {"projects": 4, "wbs_elements": 7, "planned_finish_passed": 2, "late": 1, "without_a_planned_finish": 1,
                             "found_by_the_visible_number": 0, "found_by_the_internal_number": 7,
                             "p100": {"on_wbs_elements": 1500.0, "on_its_networks": 700.0, "booked": 2200.0, "with_the_plan_version": 6500.0},
                             "cost_lines": 8, "all_rows": 12550.0, "lines_of_no_project": 2, "orders": 5, "networks": 4, "orders_on_a_wbs_element": 4}},
    "planning": {"tables": 6, "orphans": [("EKPO", "EBAN", 1), ("EBAN", "EKPO", 1)], "row_checks": {"RC36": 1, "RC37": 1, "RC38": 1},
                 "numbers": {"items": 8, "asked_for": 400.0, "ordered": 150.0, "plain_difference": 250.0, "on_deleted_items": 40.0, "given_up": 40.0,
                             "waiting": 170.0, "items_waiting": 3, "waiting_by_status_n": 140.0, "items_by_status_n": 2, "items_with_an_rfq_only": 1,
                             "item_7": {"orders": 2, "ordered_by_the_link": 10.0, "on_the_order_it_names": 4.0}}},
    "foreign_trade": {"tables": 10, "orphans": [("LIKP", "EIKP", 1)], "row_checks": {"RC39": 1, "RC40": 1, "RC41": 1},
                      "numbers": {"deliveries": 5, "deliveries_abroad": 4, "with_foreign_trade_data": 3, "headers": 5, "items": 7,
                                  "deliveries_lacking_a_code": 1, "materials_lacking_a_code": 1, "items_without_a_value": 1,
                                  "value_plain_sum": 3700.0, "value_of_the_invoices": 2500.0, "value_of_the_deliveries": 2500.0,
                                  "headers_of_deliveries": 3, "headers_of_invoices": 1, "headers_not_complete": 1, "invoices_with_their_own_data": 1}},
}


def schema(sample: str = "projects", name: str = "sap"):
    from .schema import Column, Schema, Table
    s = Schema(schema=name)
    for table, (cols, types, _rows) in tables(sample).items():
        s.tables[table] = Table(table, [Column(c, k.lower()) for c, k in zip(cols, types)], schema=name)
    return s


def source(sample: str = "projects", name: str = "sap"):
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
    return Source("folder", f"Sample for the SAP module {sample} ({LABEL}; fabric_backend.sap_modules_more2_demo)", schema(sample, name),
                  _sqlite_execute(con), "sqlite", [f"Synthetic rows from fabric_backend.sap_modules_more2_demo: {LABEL}."], con.close)


def _numbers(sample: str, src) -> dict:
    """The sums and counts the documentation quotes, asked of the rows with plain SQL."""
    s = src.schema.schema
    one = lambda sql: next(iter(src.execute(sql.replace("{s}", f"[{s}]"))))["x"]
    if sample == "projects":
        # work that is not finished: an operation of an order on one of the project's WBS elements without an actual finish
        unfinished = ("EXISTS (SELECT 1 FROM {s}.[PRPS] AS w JOIN {s}.[AUFK] AS o ON o.MANDT = w.MANDT AND o.PSPEL = w.PSPNR "
                      "JOIN {s}.[AFKO] AS h ON h.MANDT = o.MANDT AND h.AUFNR = o.AUFNR JOIN {s}.[AFVV] AS v ON v.MANDT = h.MANDT AND v.AUFPL = h.AUFPL "
                      "WHERE w.MANDT = p.MANDT AND w.PSPHI = p.PSPNR AND v.IEDD IS NULL)")
        passed = f"p.PLSEZ IS NOT NULL AND p.PLSEZ < '{TODAY}'"
        on_wbs = ("SELECT SUM(c.WKGBTR) FROM {s}.[COEP] AS c JOIN {s}.[PRPS] AS w ON w.MANDT = c.MANDT AND w.OBJNR = c.OBJNR "
                  "JOIN {s}.[PROJ] AS p ON p.MANDT = w.MANDT AND p.PSPNR = w.PSPHI WHERE p.PSPID = 'P-100'")
        on_orders = ("SELECT SUM(c.WKGBTR) FROM {s}.[COEP] AS c JOIN {s}.[AUFK] AS o ON o.MANDT = c.MANDT AND o.OBJNR = c.OBJNR "
                     "JOIN {s}.[PRPS] AS w ON w.MANDT = o.MANDT AND w.PSPNR = o.PSPEL JOIN {s}.[PROJ] AS p ON p.MANDT = w.MANDT AND p.PSPNR = w.PSPHI "
                     "WHERE p.PSPID = 'P-100' AND c.VERSN = '000'")
        return {"projects": one("SELECT COUNT(*) AS x FROM {s}.[PROJ]"), "wbs_elements": one("SELECT COUNT(*) AS x FROM {s}.[PRPS]"),
                "planned_finish_passed": one(f"SELECT COUNT(*) AS x FROM {{s}}.[PROJ] AS p WHERE {passed}"),
                "late": one(f"SELECT COUNT(*) AS x FROM {{s}}.[PROJ] AS p WHERE {passed} AND {unfinished}"),
                "without_a_planned_finish": one("SELECT COUNT(*) AS x FROM {s}.[PROJ] WHERE PLSEZ IS NULL"),
                "found_by_the_visible_number": one("SELECT COUNT(*) AS x FROM {s}.[PRPS] AS w JOIN {s}.[PROJ] AS p ON p.MANDT = w.MANDT AND p.PSPID = w.PSPHI"),
                "found_by_the_internal_number": one("SELECT COUNT(*) AS x FROM {s}.[PRPS] AS w JOIN {s}.[PROJ] AS p ON p.MANDT = w.MANDT AND p.PSPNR = w.PSPHI"),
                "p100": {"on_wbs_elements": one(f"SELECT ({on_wbs} AND c.VERSN = '000') AS x"), "on_its_networks": one(f"SELECT ({on_orders}) AS x"),
                         "booked": one(f"SELECT ({on_wbs} AND c.VERSN = '000') + ({on_orders}) AS x"), "with_the_plan_version": one(f"SELECT ({on_wbs}) AS x")},
                "cost_lines": one("SELECT COUNT(*) AS x FROM {s}.[COEP]"), "all_rows": one("SELECT SUM(WKGBTR) AS x FROM {s}.[COEP]"),
                "lines_of_no_project": one("SELECT COUNT(*) AS x FROM {s}.[COEP] AS c WHERE NOT EXISTS (SELECT 1 FROM {s}.[PRPS] AS w WHERE w.OBJNR = c.OBJNR) "
                                           "AND NOT EXISTS (SELECT 1 FROM {s}.[AUFK] AS o WHERE o.OBJNR = c.OBJNR AND o.PSPEL <> '')"),
                "orders": one("SELECT COUNT(*) AS x FROM {s}.[AUFK]"), "networks": one("SELECT COUNT(*) AS x FROM {s}.[AUFK] WHERE AUTYP = '20'"),
                "orders_on_a_wbs_element": one("SELECT COUNT(*) AS x FROM {s}.[AUFK] WHERE PSPEL <> ''")}
    if sample == "planning":
        live = "LOEKZ = '' AND EBAKZ = ''"
        seven = "BANFN = '0010000007' AND BNFPO = '00010'"
        return {"items": one("SELECT COUNT(*) AS x FROM {s}.[EBAN]"), "asked_for": one("SELECT SUM(MENGE) AS x FROM {s}.[EBAN]"),
                "ordered": one("SELECT SUM(BSMNG) AS x FROM {s}.[EBAN]"), "plain_difference": one("SELECT SUM(MENGE - BSMNG) AS x FROM {s}.[EBAN]"),
                "on_deleted_items": one("SELECT SUM(MENGE - BSMNG) AS x FROM {s}.[EBAN] WHERE LOEKZ <> ''"),
                "given_up": one("SELECT SUM(MENGE - BSMNG) AS x FROM {s}.[EBAN] WHERE LOEKZ = '' AND EBAKZ <> ''"),
                "waiting": one(f"SELECT SUM(MENGE - BSMNG) AS x FROM {{s}}.[EBAN] WHERE {live}"),
                "items_waiting": one(f"SELECT COUNT(*) AS x FROM {{s}}.[EBAN] WHERE {live} AND MENGE > BSMNG"),
                "waiting_by_status_n": one(f"SELECT SUM(MENGE - BSMNG) AS x FROM {{s}}.[EBAN] WHERE {live} AND STATU IN ('N', 'A')"),
                "items_by_status_n": one(f"SELECT COUNT(*) AS x FROM {{s}}.[EBAN] WHERE {live} AND STATU IN ('N', 'A')"),
                "items_with_an_rfq_only": one(f"SELECT COUNT(*) AS x FROM {{s}}.[EBAN] WHERE {live} AND STATU = 'A'"),
                "item_7": {"orders": one(f"SELECT COUNT(DISTINCT EBELN) AS x FROM {{s}}.[EKPO] WHERE {seven}"),
                           "ordered_by_the_link": one(f"SELECT SUM(MENGE) AS x FROM {{s}}.[EKPO] WHERE {seven}"),
                           "on_the_order_it_names": one(f"SELECT SUM(o.MENGE) AS x FROM {{s}}.[EBAN] AS r JOIN {{s}}.[EKPO] AS o ON o.MANDT = r.MANDT AND o.EBELN = r.EBELN "
                                                        f"AND o.EBELP = r.EBELP WHERE r.{seven.replace(' AND ', ' AND r.')}")}}
    abroad = "SELECT d.VBELN, d.EXNUM FROM {s}.[LIKP] AS d JOIN {s}.[KNA1] AS k ON k.MANDT = d.MANDT AND k.KUNNR = d.KUNNR WHERE k.LAND1 <> 'SE'"
    return {"deliveries": one("SELECT COUNT(*) AS x FROM {s}.[LIKP]"), "deliveries_abroad": one(f"SELECT COUNT(*) AS x FROM ({abroad}) AS a"),
            "with_foreign_trade_data": one("SELECT COUNT(*) AS x FROM {s}.[LIKP] AS d JOIN {s}.[EIKP] AS h ON h.MANDT = d.MANDT AND h.EXNUM = d.EXNUM"),
            "headers": one("SELECT COUNT(*) AS x FROM {s}.[EIKP]"), "items": one("SELECT COUNT(*) AS x FROM {s}.[EIPO]"),
            "deliveries_lacking_a_code": one("SELECT COUNT(DISTINCT d.VBELN) AS x FROM {s}.[LIKP] AS d JOIN {s}.[EIPO] AS i ON i.MANDT = d.MANDT AND i.EXNUM = d.EXNUM WHERE i.STAWN = ''"),
            "materials_lacking_a_code": one("SELECT COUNT(*) AS x FROM {s}.[MARC] WHERE STAWN = ''"),
            "items_without_a_value": one("SELECT COUNT(*) AS x FROM {s}.[EIPO] WHERE GRWRT = 0"),
            "value_plain_sum": one("SELECT SUM(GRWRT) AS x FROM {s}.[EIPO]"),
            "value_of_the_invoices": one("SELECT SUM(NETWR) AS x FROM {s}.[VBRK]"),
            "value_of_the_deliveries": one("SELECT SUM(i.GRWRT) AS x FROM {s}.[EIPO] AS i JOIN {s}.[EIKP] AS h ON h.MANDT = i.MANDT AND h.EXNUM = i.EXNUM WHERE h.AHBAS = '2LI'"),
            "headers_of_deliveries": one("SELECT COUNT(*) AS x FROM {s}.[EIKP] WHERE AHBAS = '2LI'"), "headers_of_invoices": one("SELECT COUNT(*) AS x FROM {s}.[EIKP] WHERE AHBAS = '2FA'"),
            "headers_not_complete": one("SELECT COUNT(*) AS x FROM {s}.[EIKP] WHERE AUSOK = ''"),
            "invoices_with_their_own_data": one("SELECT COUNT(*) AS x FROM {s}.[VBRK] AS b WHERE NOT EXISTS (SELECT 1 FROM {s}.[LIKP] AS d WHERE d.EXNUM = b.EXNUM)")}


def facts(sample: str = "projects") -> dict:
    """What the engine finds on one sample, measured now, with KRUSGRAPH_SAP_MODULES and KRUSGRAPH_ROW_CHECKS on for this
    run only: the plan (keys and links with their rules), validate_plan's counts, the orphans, the row checks and the sums
    the documentation quotes."""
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
