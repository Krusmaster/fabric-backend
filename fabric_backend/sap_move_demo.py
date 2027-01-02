"""An invented company before and after a move from SAP ERP to SAP S/4HANA, for sap_move.py (round SAPMIG1, 2 January 2027).

    python -m fabric_backend.sap_move_demo            # what the mapping and the comparison say, as JSON

Every value is made up: company codes 1000 (SEK) and 2000 (EUR), documents numbered from 1, materials M-1 and M-2. No row
comes from an SAP system, an SAP customer or SAP's own demo data. The rows are written to fit the mapping, so a run shows
what the engine says on tables of this shape, never that the mapping is right about a real system. Schema `ecc` is the old
system's copy, schema `s4` the new one's. KRUSGRAPH_SAP_MOVE must be on; facts() turns it on for its own run only.

What is planted (EXPECTED says what each check should find):

- **History left behind.** Company code 1000 has four documents of 2024 in `ecc` and none in `s4`: only in old.
- **After the cut-over day.** Company code 1000 has two documents of 2027 in `s4` only: only in new.
- **A missing document.** Company code 2000 has six documents of 2026 in `ecc` and five in `s4`: differs.
- **Rounding.** Two documents of company code 2000 in 2025 are a cent apart on each line: the same rows and documents,
  totals within a cent per row.
- **A second ledger.** ACDOCA holds every posting in ledger 0L and again in ledger 2L: a plain sum counts each twice.
- **A split line.** One document of company code 1000 in 2026 has three lines in ACDOCA and two in BSEG, with the same
  total: the number of lines differs for a good reason, the documents and totals agree.
- **A row that is no document line.** MATDOC has one row with another RECORD_TYPE: counted plainly it is a movement too many.
- **Two units.** Material movements are in ST and in KG: each unit is compared on its own.
- **Custom names.** Table ZPRICELIST is in `ecc` only. BSEG.ZZREGION is found again in ACDOCA; VBUK.ZZCHANNEL is not found
  in VBAK, LIKP or VBRK.
- **Names that changed.** KONV and PRCD_ELEMENTS, VBUK and the status column of VBAK, MKPF with MSEG and MATDOC, the index
  table BSIS that `s4` does not have.
"""
from __future__ import annotations

import json
import os
import sqlite3

LABEL = "synthetic, shaped like SAP tables, not SAP data"
OLD, NEW = "ecc", "s4"
_C = "100"
_AMT, _QTY = "decimal", "decimal"
# (company code, year) -> documents; each document has a debit and a credit line of the same amount
_DOCS = {("1000", 2024): 4, ("1000", 2025): 6, ("1000", 2026): 8, ("2000", 2025): 5, ("2000", 2026): 6}
_CUR = {"1000": "SEK", "2000": "EUR"}


def _docs():
    n = 0
    for (bukrs, year), count in _DOCS.items():
        for i in range(count):
            n += 1
            yield bukrs, year, f"{n:010d}", i, round(1000 + 37.5 * n, 2)


def _old() -> dict:
    bkpf, bseg = [], []
    for bukrs, year, belnr, i, amount in _docs():
        bkpf.append((_C, bukrs, belnr, year, "SA", f"{year}-0{1 + i % 9}-15", _CUR[bukrs]))
        bseg.append((_C, bukrs, belnr, year, "001", "S", amount, amount, "0000400000", "", "NORTH"))
        bseg.append((_C, bukrs, belnr, year, "002", "H", amount, amount, "0000140000", "0000000001", "NORTH"))
    orders = [(_C, f"{i:010d}", "2026-03-01", "OR", "C", f"{1 + i % 5:010d}", 500.0 * i, "SEK" if i % 2 else "EUR", f"K{i:09d}") for i in range(1, 7)]
    moves = [("4900000001", "0001", "101", "M-1", "S", 120.0, "ST"), ("4900000002", "0001", "201", "M-1", "H", 30.0, "ST"),
             ("4900000003", "0001", "101", "M-2", "S", 50.0, "KG"), ("4900000004", "0001", "261", "M-2", "H", 12.5, "KG")]
    return {
        "T001": ({"MANDT": "varchar", "BUKRS": "varchar", "BUTXT": "varchar", "WAERS": "varchar"},
                 [(_C, "1000", "Alpha AB", "SEK"), (_C, "2000", "Alpha GmbH", "EUR")]),
        "BKPF": ({"MANDT": "varchar", "BUKRS": "varchar", "BELNR": "varchar", "GJAHR": "int", "BLART": "varchar", "BUDAT": "date", "WAERS": "varchar"}, bkpf),
        "BSEG": ({"MANDT": "varchar", "BUKRS": "varchar", "BELNR": "varchar", "GJAHR": "int", "BUZEI": "varchar", "SHKZG": "varchar", "DMBTR": _AMT,
                  "WRBTR": _AMT, "HKONT": "varchar", "KUNNR": "varchar", "ZZREGION": "varchar"}, bseg),
        "BSIS": ({"MANDT": "varchar", "BUKRS": "varchar", "HKONT": "varchar", "GJAHR": "int", "BELNR": "varchar", "BUZEI": "varchar", "DMBTR": _AMT},
                 [(r[0], r[1], r[8], r[3], r[2], r[4], r[6]) for r in bseg if r[5] == "S"]),
        "KNA1": ({"MANDT": "varchar", "KUNNR": "varchar", "NAME1": "varchar", "LAND1": "varchar"},
                 [(_C, f"{i:010d}", f"Customer {i}", "SE") for i in range(1, 6)]),
        "VBAK": ({"MANDT": "varchar", "VBELN": "varchar", "ERDAT": "date", "AUART": "varchar", "VBTYP": "varchar", "KUNNR": "varchar", "NETWR": _AMT,
                  "WAERK": "varchar", "KNUMV": "varchar"}, orders),
        "VBUK": ({"MANDT": "varchar", "VBELN": "varchar", "GBSTK": "varchar", "ZZCHANNEL": "varchar"}, [(_C, o[1], "C", "WEB") for o in orders]),
        "KONV": ({"MANDT": "varchar", "KNUMV": "varchar", "KPOSN": "varchar", "STUNR": "varchar", "ZAEHK": "varchar", "KSCHL": "varchar", "KWERT": _AMT,
                  "KOLNR3": "varchar", "STUFE": "varchar"},
                 [(_C, o[8], "000010", s, "01", k, o[6] * f, "00", "00") for o in orders for s, k, f in (("010", "PR00", 1.0), ("020", "MWST", 0.25))]),
        "MKPF": ({"MANDT": "varchar", "MBLNR": "varchar", "MJAHR": "int", "BUDAT": "date"}, [(_C, m[0], 2026, "2026-05-02") for m in moves]),
        "MSEG": ({"MANDT": "varchar", "MBLNR": "varchar", "MJAHR": "int", "ZEILE": "varchar", "BWART": "varchar", "MATNR": "varchar", "WERKS": "varchar",
                  "SHKZG": "varchar", "MENGE": _QTY, "MEINS": "varchar"}, [(_C, m[0], 2026, m[1], m[2], m[3], "1000", m[4], m[5], m[6]) for m in moves]),
        "ZPRICELIST": ({"MANDT": "varchar", "MATNR": "varchar", "ZZPRICE": _AMT}, [(_C, "M-1", 12.0), (_C, "M-2", 7.5)]),
    }


def _new() -> dict:
    old = _old()
    bkpf, acdoca = [], []
    for bukrs, year, belnr, i, amount in _docs():
        if year == 2024:                                    # history that was left in the old system
            continue
        if (bukrs, year, i) == ("2000", 2026, 5):           # a document that did not arrive
            continue
        if (bukrs, year) == ("2000", 2025) and i < 2:       # a cent apart on each line
            amount = round(amount + 0.01, 2)
        bkpf.append((_C, bukrs, belnr, year, "SA", f"{year}-0{1 + i % 9}-15", _CUR[bukrs]))
        lines = [("000001", amount, "0000400000")]
        if (bukrs, year, i) == ("1000", 2026, 0):           # the credit line split in two
            lines += [("000002", -round(amount * 0.6, 2), "0000140000"), ("000003", -(amount - round(amount * 0.6, 2)), "0000140000")]
        else:
            lines.append(("000002", -amount, "0000140000"))
        for ledger in ("0L", "2L"):
            acdoca += [(_C, ledger, bukrs, year, belnr, docln, racct, hsl, _CUR[bukrs], hsl, _CUR[bukrs], "NORTH") for docln, hsl, racct in lines]
    for j in (1, 2):                                        # posted in the new system after the cut-over day
        belnr, amount = f"{9000 + j:010d}", 2500.0 * j
        bkpf.append((_C, "1000", belnr, 2027, "SA", "2027-01-02", "SEK"))
        for ledger in ("0L", "2L"):
            acdoca += [(_C, ledger, "1000", 2027, belnr, "000001", "0000400000", amount, "SEK", amount, "SEK", "NORTH"),
                       (_C, ledger, "1000", 2027, belnr, "000002", "0000140000", -amount, "SEK", -amount, "SEK", "NORTH")]
    vbak_cols = {**old["VBAK"][0], "GBSTK": "varchar"}
    mseg, mkpf = old["MSEG"][1], {r[1]: r[3] for r in old["MKPF"][1]}
    matdoc = [(m[0], m[1], m[2], m[3], "MDOC", m[4], m[5], m[6], m[7], m[8], m[9], mkpf[m[1]]) for m in mseg]
    matdoc.append((_C, "", 2026, "0000", "MIG_DELTA", "", "M-1", "1000", "S", 90.0, "ST", "2026-05-01"))
    return {
        "T001": old["T001"], "KNA1": old["KNA1"],
        "BKPF": (old["BKPF"][0], bkpf),
        "ACDOCA": ({"RCLNT": "varchar", "RLDNR": "varchar", "RBUKRS": "varchar", "GJAHR": "int", "BELNR": "varchar", "DOCLN": "varchar", "RACCT": "varchar",
                    "HSL": _AMT, "RHCUR": "varchar", "WSL": _AMT, "RWCUR": "varchar", "ZZREGION": "varchar"}, acdoca),
        "VBAK": (vbak_cols, [(*o, "C") for o in old["VBAK"][1]]),
        "PRCD_ELEMENTS": ({"CLIENT": "varchar", "KNUMV": "varchar", "KPOSN": "varchar", "STUNR": "varchar", "ZAEHK": "varchar", "KSCHL": "varchar",
                           "KWERT": _AMT, "WAERK": "varchar"}, [(*k[:7], "SEK") for k in old["KONV"][1]]),
        "MATDOC": ({"MANDT": "varchar", "MBLNR": "varchar", "MJAHR": "int", "ZEILE": "varchar", "RECORD_TYPE": "varchar", "BWART": "varchar",
                    "MATNR": "varchar", "WERKS": "varchar", "SHKZG": "varchar", "MENGE": _QTY, "MEINS": "varchar", "BUDAT": "date"}, matdoc),
    }


def tables() -> dict[str, dict]:
    return {OLD: _old(), NEW: _new()}


EXPECTED = {
    "documents": {"equal": 3, "differs": 1, "only in old": 1, "only in new": 1},
    "ledger_lines_per_ledger": {"equal": 2, "differs by rounding size": 1, "differs": 1, "only in old": 1, "only in new": 1},
    "material_documents": {"equal": 2},
    "conditions": {"equal": 1},
    "custom_tables": ["ecc.ZPRICELIST"],
    "custom_columns": {"ecc.BSEG.ZZREGION": ["s4.ACDOCA"], "ecc.VBUK.ZZCHANNEL": "no", "s4.ACDOCA.ZZREGION": ["ecc.BSEG"]},
}


def database():
    """(combined Schema, execute, close) over the two invented schemas in SQLite (in memory)."""
    from . import multi_schema
    from .dialects import sqlite_sql
    from .schema import Schema
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    parts = []
    for schema, tabs in tables().items():
        con.execute(f"ATTACH DATABASE ':memory:' AS [{schema}]")
        info = []
        for t, (cols, rows) in tabs.items():
            con.execute(f"CREATE TABLE [{schema}].[{t}] ({', '.join(f'[{c}]' for c in cols)})")
            con.executemany(f"INSERT INTO [{schema}].[{t}] VALUES ({', '.join('?' * len(cols))})", rows)
            info += [(schema, t, c, k, i) for i, (c, k) in enumerate(cols.items(), 1)]
        parts.append(Schema.from_information_schema(info, schema=schema))

    def execute(sql):
        execute.seen.append(sql)
        return [dict(r) for r in con.execute(sqlite_sql(sql))]
    execute.seen = []
    return multi_schema.combine(parts), execute, con.close


def facts() -> dict:
    """What the mapping and the comparison say on the invented company, measured now, with KRUSGRAPH_SAP_MOVE on for
    this run only; and the plain sums the documentation quotes."""
    from . import sap_move
    from .infer import plan
    before = os.environ.get(sap_move.FLAG)
    os.environ[sap_move.FLAG] = "1"
    schema, execute, close = database()
    try:
        p = plan(schema, execute=execute)
        moved, compared = sap_move.draft(p), sap_move.section(p, execute)
        one = lambda sql: next(iter(execute(sql)))["x"]
        ledger = next(c for c in compared["checks"] if c["check"] == "ledger_lines")
        return {
            "label": LABEL, "old_schema": OLD, "new_schema": NEW,
            "tables": {OLD: len(tables()[OLD]), NEW: len(tables()[NEW])},
            "mapping": {"rows_in_file": len(sap_move.mapping()["rows"]), "rows_that_apply": len(moved["rows"]),
                        "kinds": {r["id"]: r["kind"] for r in moved["rows"]}, "states": {r["id"]: r["state"] for r in moved["rows"]},
                        "links_to_rework": [x["link"] for x in moved["plan"]["links_to_rework"]],
                        "filters_to_check": moved["plan"]["filters_to_check"],
                        "custom_tables": [x["table"] for x in moved["custom"]["tables"]],
                        "custom_columns": {f"{x['table']}.{x['column']}": x["found_in_the_other_schema"] for x in moved["custom"]["columns"]},
                        "same_name_tables": moved["same_name_tables"], "decisions": moved["decisions"]},
            "comparison": {"summary": compared["summary"],
                           "checks": {c["check"] + ("." + c["table"] if c.get("table") else ""):
                                      ({x["ledger"]: x["states"] for x in c["ledgers"]} if "ledgers" in c else c.get("states", c.get("not_compared")))
                                      for c in compared["checks"]},
                           "ledger_rows": {x["ledger"]: x["rows"] for x in ledger["ledgers"]},
                           "decisions": compared["decisions"], "statements": len(execute.seen)},
            "numbers": {
                "documents_old": one(f"SELECT COUNT(*) AS x FROM [{OLD}].[BKPF]"), "documents_new": one(f"SELECT COUNT(*) AS x FROM [{NEW}].[BKPF]"),
                "lines_old": one(f"SELECT COUNT(*) AS x FROM [{OLD}].[BSEG]"), "lines_new_all_ledgers": one(f"SELECT COUNT(*) AS x FROM [{NEW}].[ACDOCA]"),
                "lines_new_one_ledger": one(f"SELECT COUNT(*) AS x FROM [{NEW}].[ACDOCA] WHERE RLDNR = '0L'"),
                "debit_1000_2026_old": one(f"SELECT SUM(DMBTR) AS x FROM [{OLD}].[BSEG] WHERE BUKRS = '1000' AND GJAHR = 2026 AND SHKZG = 'S'"),
                "debit_1000_2026_new_one_ledger": one(f"SELECT SUM(HSL) AS x FROM [{NEW}].[ACDOCA] WHERE RBUKRS = '1000' AND GJAHR = 2026 AND RLDNR = '0L' AND HSL > 0"),
                "debit_1000_2026_new_all_ledgers": one(f"SELECT SUM(HSL) AS x FROM [{NEW}].[ACDOCA] WHERE RBUKRS = '1000' AND GJAHR = 2026 AND HSL > 0"),
                "plain_sum_old_unsigned_1000_2026": one(f"SELECT SUM(DMBTR) AS x FROM [{OLD}].[BSEG] WHERE BUKRS = '1000' AND GJAHR = 2026"),
                "matdoc_rows": one(f"SELECT COUNT(*) AS x FROM [{NEW}].[MATDOC]"), "mseg_rows": one(f"SELECT COUNT(*) AS x FROM [{OLD}].[MSEG]"),
                "matdoc_document_lines": one(f"SELECT COUNT(*) AS x FROM [{NEW}].[MATDOC] WHERE RECORD_TYPE = 'MDOC'"),
                "conditions_old": one(f"SELECT COUNT(*) AS x FROM [{OLD}].[KONV]"), "conditions_new": one(f"SELECT COUNT(*) AS x FROM [{NEW}].[PRCD_ELEMENTS]"),
            },
        }
    finally:
        close()
        os.environ.pop(sap_move.FLAG, None) if before is None else os.environ.__setitem__(sap_move.FLAG, before)


if __name__ == "__main__":
    print(json.dumps(facts(), indent=1, ensure_ascii=False, default=str))
