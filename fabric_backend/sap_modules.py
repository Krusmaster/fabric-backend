"""SAPMOD1 (1 January 2027): three more modules of the SAP pack, behind the operator switch KRUSGRAPH_SAP_MODULES (off by
default: the pack, its counts, its manifest and every answer stay as before).

| Module | Tables | File |
|---|---|---|
| inventory | MKPF, MSEG, MATDOC (SAP S/4HANA), MARC, MARD, MBEW, MARM | sap_module_data/inventory.json |
| warehouse_ewm | /SCWM/ORDIM_C, /SCWM/ORDIM_O, /SCWM/WHO, /SCWM/LAGP and six warehouse request tables in /SCDL/ | sap_module_data/warehouse_ewm.json |
| production | AFKO, AFPO, RESB, AFRU, MAST; SAPPLANT1 adds AUFK, AFVC, AFVV, CRHD | sap_module_data/production.json |
| maintenance (SAPPLANT1) | QMEL, QMIH, AFIH, EQUI, EQUZ, ILOA, IFLOT | sap_module_data/maintenance.json |

The files follow packs/pack.schema.json and are kept outside packs/sap/, so that the shipped pack, its manifest and the
skill's reference files do not change. Every table, key and link names a public page of SAP Help Portal read on 1 January
2027; what no page read states is left out (the keys of T156, MCHB, STKO, STPO, /SCWM/QUAN, /LIME/NQUAN, /SCWM/HUHDR and
/SCDL/DB_REFDOC among them), and such a table is read by the general rules, as any unknown table is. Nothing here was
checked against an SAP system: a pack is a suggestion with a source, and validate_plan counts it in the rows.

**Names with a slash.** A table of SAP's /SCWM/ or /SCDL/ namespace cannot keep its slashes in every store. The pack's
name matching compares letters and digits only (sap_pack.table_name), so `/SCWM/ORDIM_C`, `SCWM_ORDIM_C`,
`_SCWM_ORDIM_C`, `scwm__ordim_c` and `bronze.sap_scwm_ordim_c` are all the same table. A name that drops the namespace
(`ORDIM_C`) is not matched by name.

**Row checks** (in validate_plan's `row_checks`, with KRUSGRAPH_ROW_CHECKS as well; counts only, one statement per table):

| Rule | Table | What is counted |
|---|---|---|
| RC7 | MSEG, MATDOC | Lines that take from stock (SHKZG = H). MENGE has no sign, so a plain sum adds them to the receipts. In MATDOC, RC7, RC8 and RC10 count the document lines only (RECORD_TYPE = MDOC) |
| RC8 | MSEG, MATDOC | Lines entered in another unit than the base unit (ERFME, MEINS): a sum of ERFMG adds different units |
| RC9 | MATDOC | Rows that are not document lines (RECORD_TYPE other than MDOC) |
| RC10 | MATDOC | Lines marked as cancelled (CANCELLED): the line and its reversal are both rows |
| RC11 | /SCWM/ORDIM_C | Tasks whose alternative unit is not the base unit (ALTME, MEINS): a sum of NISTA adds different units |
| RC12 | /SCWM/ORDIM_C | Tasks that moved another quantity than was asked for (NISTM, VSOLM) |
| RC13 | AUFK | orders that are neither production nor process orders (AUTYP) |
| RC14 | AFRU | cancelled confirmations and the rows that cancel them (STOKZ, STZHL) |
| RC15 | AFVV | operations with confirmed scrap (XMNGA) |
| RC16 | AFVV | different units of the operation quantities (MEINH) |
| RC17 | AFVV | operations without an actual finish (IEDD) |
| RC18 | QMIH | breakdowns without an end (MSAUS, AUSBS) |
| RC19 | QMIH | a malfunction start without the breakdown indicator |
| RC20 | QMIH | different units of the breakdown duration |
| RC21 | QMIH | the same equipment and start on several notifications |
| RC22 | EQUZ | equipment with more than one time segment |

RC13 to RC22 are round SAPPLANT1's, in sap_plant.py.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from . import sap_plant                                 # SAPPLANT1: RC13 to RC22, production and maintenance

FLAG = "KRUSGRAPH_SAP_MODULES"
_ON = {"1", "true", "yes", "on"}
DIR = Path(__file__).parent / "sap_module_data"
RULES = ("RC7", "RC8", "RC9", "RC10", "RC11", "RC12") + sap_plant.RULES


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


@lru_cache(maxsize=None)
def _files() -> str:
    return json.dumps([json.loads(f.read_text(encoding="utf-8")) for f in sorted(DIR.glob("*.json"))])


def modules() -> list[dict]:
    """The module files as they are, whichever switch is on (what the tests and the documentation read)."""
    return json.loads(_files())


def extended(pack: dict) -> dict:
    """The merged SAP pack with the three modules, in place; as it is with the switch off. A table the pack already has keeps its entry."""
    if not on():
        return pack
    have = {(r["source"], tuple(r["source_cols"]), r["target"]) for r in pack["relationships"]}
    from . import sap_modules_more                       # SAPMORE1: four more modules, under the same switch
    sap_modules_more.extend(pack, have)
    from . import sap_modules_more2                      # SAPMORE2: projects, purchase requisitions, foreign trade
    sap_modules_more2.extend(pack, have)
    for m in modules():
        pack["modules"].append({"module": m["module"], "title": m["title"], "status": m["status"], "file": f"sap_module_data/{m['module']}.json"})
        pack["sources"].update(m["sources"])
        for t in m["tables"]:
            pack["tables"].setdefault(t["name"], {**t, "module": m["module"]})
        for r in m["relationships"]:
            if (r["source"], tuple(r["source_cols"]), r["target"]) not in have:
                pack["relationships"].append({**r, "module": m["module"]})
        pack["traps"] += [{**t, "module": m["module"]} for t in m["traps"]]
    return pack


# ------------------------------------------------------------------------------------------------------- row checks
def candidates(by: dict, cols) -> list[dict]:
    """The module tables each rule reads. `by` maps (place, pack table) to the schema's table, `cols(table, *names)` gives
    the table's own column names or None (both from sap_row_checks.candidates). [] with the switch off."""
    if not on():
        return []
    out = []
    for (_, p), t in by.items():
        kind = (cols(t, "RECORD_TYPE") or {}).get("RECORD_TYPE") if p == "MATDOC" else None     # only the document lines of MATDOC
        if p in ("MSEG", "MATDOC"):
            if c := cols(t, "SHKZG", "MENGE"):
                out.append({"rule": "RC7", "table": t, "column": c["MENGE"], "side": c["SHKZG"], "lines": kind})
            if c := cols(t, "ERFME", "MEINS"):
                out.append({"rule": "RC8", "table": t, "column": c["ERFME"], "other_column": c["MEINS"], "sum": "ERFMG", "lines": kind})
        if p == "MATDOC":
            if kind:
                out.append({"rule": "RC9", "table": t, "column": kind})
            if c := cols(t, "CANCELLED"):
                out.append({"rule": "RC10", "table": t, "column": c["CANCELLED"], "lines": kind})
        if p == "/SCWM/ORDIM_C":
            if c := cols(t, "ALTME", "MEINS"):
                out.append({"rule": "RC11", "table": t, "column": c["ALTME"], "other_column": c["MEINS"], "sum": "NISTA"})
            if c := cols(t, "NISTM", "VSOLM"):
                out.append({"rule": "RC12", "table": t, "column": c["NISTM"], "other_column": c["VSOLM"]})
    from . import sap_modules_more, sap_modules_more2    # SAPMORE1: RC23 to RC32; SAPMORE2: RC33 to RC41
    return out + sap_plant.candidates(by, cols) + sap_modules_more.candidates(by, cols) + sap_modules_more2.candidates(by, cols)


def sql(c: dict, schema: str, d) -> str:
    if c["rule"] in sap_plant.RULES:
        return sap_plant.sql(c, schema, d)
    q, trim = d.quote, lambda x: f"UPPER(LTRIM(RTRIM({x})))"
    a = q(c["column"])
    if c["rule"] == "RC7":
        hit = f"{trim(q(c['side']))} = 'H'"
    elif c["rule"] in ("RC8", "RC11"):
        hit = f"{trim(a)} <> '' AND {trim(q(c['other_column']))} <> '' AND {trim(a)} <> {trim(q(c['other_column']))}"
    elif c["rule"] == "RC9":
        hit = f"{trim(a)} <> 'MDOC'"
    elif c["rule"] == "RC10":
        hit = f"{trim(a)} = 'X'"
    else:
        hit = f"{a} <> {q(c['other_column'])}"
    lines = f" WHERE {trim(q(c['lines']))} = 'MDOC'" if c.get("lines") else ""
    return f"SELECT {d.count}(*) AS n, SUM(CASE WHEN {hit} THEN 1 ELSE 0 END) AS hits FROM {d.table(schema, c['table'])}{lines}"


def words(c: dict, n: int, hits: int) -> str:
    if c["rule"] in sap_plant.RULES:
        return sap_plant.words(c, n, hits)
    one, t = hits == 1, c["table"]
    if c["rule"] == "RC7":
        return (f"{hits} of {n} lines in {t} {'takes' if one else 'take'} from stock ({c['side']} = H). {c['column']} has no sign: a plain sum adds "
                f"{'it' if one else 'them'} to the receipts. Count {'it' if one else 'them'} as minus")
    if c["rule"] in ("RC8", "RC11"):
        return (f"{hits} of {n} {'lines' if c['rule'] == 'RC8' else 'tasks'} in {t} {'has' if one else 'have'} another unit in {c['column']} than in "
                f"{c['other_column']}. A sum of {c['sum']} adds different units: add the quantity in the base unit, or group by the unit")
    if c["rule"] == "RC9":
        return (f"{hits} of {n} rows in {t} {'is not a document line' if one else 'are not document lines'} ({c['column']} is not MDOC). A count of rows, "
                f"or a sum over them, is not a count or a sum of goods movements: keep {c['column']} = MDOC for that")
    if c["rule"] == "RC10":
        return (f"{hits} of {n} lines in {t} {'is' if one else 'are'} marked as cancelled ({c['column']}). The cancelled line and its reversal are both "
                f"rows: a count of lines includes both, and the quantities cancel only when the sign is used")
    return (f"{hits} of {n} tasks in {t} moved another quantity than was asked for ({c['column']}, {c['other_column']}). What was asked for and what "
            f"was moved are two sums: say which one a number is")
