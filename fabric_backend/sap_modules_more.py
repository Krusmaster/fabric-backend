"""SAPMORE1 (2 January 2027): four more modules of the SAP pack, behind the same operator switch as the first three,
KRUSGRAPH_SAP_MODULES (off by default: the pack, its counts, its manifest and every answer stay as before).

| Module | Tables | File |
|---|---|---|
| warehouse_wm | LTAK, LTAP, LQUA (SAP ERP Warehouse Management, the older relative of EWM) | sap_module_data/more/warehouse_wm.json |
| transport | VTTK, VTTP, VEKP, VEPO (shipments and handling units) | sap_module_data/more/transport.json |
| quality_batch | QALS, MCHA (inspection lots and batches) | sap_module_data/more/quality_batch.json |
| finance_two | COBK, COEP, UKMBP_CMS_SGM, UKM_TOTALS (cost postings, credit limit and exposure) | sap_module_data/more/finance_two.json |

The files follow packs/pack.schema.json and are in a folder of their own, so the first three modules and what is pinned
on them stay as they are. Every table, key and link names a public page of SAP Help Portal read on 1 or 2 January 2027.
What no page read states is left out and read by the general rules, as any unknown table is: the keys of LAGP, LTBK, LTBP,
VTTS, QAVE, QAMR, MCH1, MCHB, CHVW, SER01, OBJK, ANLA and ANEP among them, and every table of SAP Transportation
Management. Four keys are in the pack although SAP's page only lists the fields and does not call them the key (VTTK,
VEPO, COBK, UKM_TOTALS; UKMBP_CMS_SGM likewise): each table's note says so. Nothing here was checked against an SAP
system: a pack is a suggestion with a source, and validate_plan counts it in the rows.

**Which warehouse a source uses.** `warehouse(names)` reads table names only: LTAK, LTAP or LQUA mean SAP ERP Warehouse
Management, /SCWM/ORDIM_C or /SCWM/ORDIM_O mean EWM, and a source can hold both.

**Row checks** (in validate_plan's `row_checks`, with KRUSGRAPH_ROW_CHECKS as well; counts only, one statement per rule):

| Rule | Table | What is counted |
|---|---|---|
| RC23 | LTAP | Items whose alternative unit is not the base unit (ALTME, MEINS): a sum of NISTA, VSOLA or NSOLA adds different units |
| RC24 | LTAP | Items with another quantity in NISTA than in NSOLA: not moved yet, or moved another quantity than was asked for |
| RC25 | LQUA | Quants with a stock category (BESTQ): in quality inspection, blocked or returned, so not free to pick |
| RC26 | VTTP | Deliveries that are on more than one shipment item (VBELN): their weight is counted once per item |
| RC27 | VEPO | Items that are another handling unit (UNVEL), not a material |
| RC28 | MCHA | Batch numbers used by more than one material or plant (CHARG): a join on the batch number alone mixes them |
| RC29 | COEP | Lines that are credits (BEKNZ H, A or L): the sender's side of an allocation or a settlement |
| RC30 | COEP | Lines whose object currency is not the transaction currency (OWAER, TWAER): WOGBTR and WTGBTR are different sums |
| RC31 | UKMBP_CMS_SGM | Business partners with a credit account in more than one credit segment (PARTNER): a sum of limits adds them |
| RC32 | UKMBP_CMS_SGM | Credit accounts that are blocked (XBLOCKED) |
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "sap_module_data" / "more"
FILES = ("finance_two", "quality_batch", "transport", "warehouse_wm")          # SAPMORE2 keeps its own files in the same folder
# rule: (pack table, kind, columns the rule needs, what a row is called)
_SPEC = {
    "RC23": ("LTAP", "other_text", ("ALTME", "MEINS"), "transfer order items"),
    "RC24": ("LTAP", "other_number", ("NISTA", "NSOLA"), "transfer order items"),
    "RC25": ("LQUA", "set", ("BESTQ",), "quants"),
    "RC26": ("VTTP", "repeated", ("VBELN",), "deliveries"),
    "RC27": ("VEPO", "set", ("UNVEL",), "handling unit items"),
    "RC28": ("MCHA", "repeated", ("CHARG",), "batch numbers"),
    "RC29": ("COEP", "among", ("BEKNZ",), "lines"),
    "RC30": ("COEP", "other_text", ("OWAER", "TWAER"), "lines"),
    "RC31": ("UKMBP_CMS_SGM", "repeated", ("PARTNER",), "business partners"),
    "RC32": ("UKMBP_CMS_SGM", "set", ("XBLOCKED",), "credit accounts"),
}
RULES = tuple(_SPEC)
_CREDITS = ("H", "A", "L")
CLASSIC, EWM = ("LTAK", "LTAP", "LQUA"), ("/SCWM/ORDIM_C", "/SCWM/ORDIM_O")


@lru_cache(maxsize=None)
def _files() -> str:
    return json.dumps([json.loads((DIR / f"{n}.json").read_text(encoding="utf-8")) for n in FILES])


def modules() -> list[dict]:
    """The four module files as they are, whichever switch is on (what the tests and the documentation read)."""
    return json.loads(_files())


def extend(pack: dict, have: set) -> None:
    """Adds the four modules to the merged SAP pack, in place. Called by sap_modules.extended, so only with its switch on,
    and before the first three modules: a table or link the pack already has keeps its entry."""
    at = len(pack["modules"])
    for i, m in enumerate(modules()):
        pack["modules"].insert(at + i, {"module": m["module"], "title": m["title"], "status": m["status"], "file": f"sap_module_data/more/{m['module']}.json"})
        pack["sources"].update(m["sources"])
        for t in m["tables"]:
            pack["tables"].setdefault(t["name"], {**t, "module": m["module"]})
        for r in m["relationships"]:
            k = (r["source"], tuple(r["source_cols"]), r["target"])
            if k not in have:
                have.add(k)
                pack["relationships"].append({**r, "module": m["module"]})
        pack["traps"] += [{**t, "module": m["module"]} for t in m["traps"]]


def warehouse(names) -> dict:
    """Which warehouse tables a source holds, from table names alone (letters and digits compared, as the pack matches names):
    `kind` is classic (SAP ERP Warehouse Management), ewm, both or none, with the tables found and one sentence to show."""
    norm = lambda n: "".join(ch for ch in str(n).upper() if ch.isalnum())
    seen = {norm(str(n).rsplit(".", 1)[-1]) for n in names}
    found = lambda group: [t for t in group if any(s == norm(t) or s.endswith(norm(t)) for s in seen)]
    classic, ewm = found(CLASSIC), found(EWM)
    kind = "both" if classic and ewm else "classic" if classic else "ewm" if ewm else "none"
    say = {"both": "The source holds tables of both SAP ERP Warehouse Management and EWM. A total over the warehouse needs both, and they count differently: "
                   "a transfer order item is one row whether it is confirmed or not, while EWM keeps open and confirmed warehouse tasks in two tables.",
           "classic": "The source holds tables of SAP ERP Warehouse Management (transfer orders and quants), and none of EWM's warehouse tasks.",
           "ewm": "The source holds EWM's warehouse tasks, and no transfer orders or quants of SAP ERP Warehouse Management.",
           "none": "The source holds neither transfer orders (LTAK, LTAP, LQUA) nor EWM's warehouse tasks (/SCWM/ORDIM_C, /SCWM/ORDIM_O) under those names."}[kind]
    return {"kind": kind, "classic": classic, "ewm": ewm, "note": say}


# ------------------------------------------------------------------------------------------------------- row checks
def candidates(by: dict, cols) -> list[dict]:
    """The tables RC23 to RC32 read; `by` and `cols` as in sap_modules.candidates, which calls this with its switch on."""
    out = []
    for (_, p), t in by.items():
        for rule, (table, kind, names, _what) in _SPEC.items():
            if p == table and (c := cols(t, *names)):
                client = next((x[n] for n in ("MANDT", "CLIENT") if (x := cols(t, n))), None)
                out.append({"rule": rule, "table": t, "column": c[names[0]], "other_column": c[names[-1]] if len(names) > 1 else None, "client": client})
    return out


def sql(c: dict, schema: str, d) -> str:
    q, trim = d.quote, lambda x: f"UPPER(LTRIM(RTRIM({x})))"
    a, kind, table = q(c["column"]), _SPEC[c["rule"]][1], d.table(schema, c["table"])
    if kind == "repeated":
        by = ", ".join(q(x) for x in (c.get("client"), c["column"]) if x)
        return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN c > 1 THEN 1 ELSE 0 END) AS hits FROM (SELECT {by}, {d.count}(*) AS c "
                f"FROM {table} WHERE {trim(a)} <> '' GROUP BY {by}) AS g")
    if kind == "other_text":
        b = q(c["other_column"])
        hit = f"{trim(a)} <> '' AND {trim(b)} <> '' AND {trim(a)} <> {trim(b)}"
    elif kind == "other_number":
        hit = f"{a} <> {q(c['other_column'])}"
    elif kind == "among":
        hit = f"{trim(a)} IN ({', '.join(repr(v) for v in _CREDITS)})"
    else:
        hit = f"{a} IS NOT NULL AND {trim(a)} <> ''"
    return f"SELECT {d.count}(*) AS n, SUM(CASE WHEN {hit} THEN 1 ELSE 0 END) AS hits FROM {table}"


def words(c: dict, n: int, hits: int) -> str:
    one, t, rule = hits == 1, c["table"], c["rule"]
    head = f"{hits} of {n} {_SPEC[rule][3]} in {t}"
    a, b = c["column"], c.get("other_column")
    return head + {
        "RC23": f" {'has' if one else 'have'} another unit in {a} than in {b}. A sum of NISTA, VSOLA or NSOLA adds different units: add the quantity in the base unit (VSOLM, NSOLM), or group by the unit",
        "RC24": f" {'has' if one else 'have'} another quantity in {a} than in {b}: not moved yet, or moved another quantity than was asked for. What was asked for and what was moved are two sums: say which one a number is",
        "RC25": f" {'has' if one else 'have'} a stock category ({a}): stock in quality inspection, blocked or returned. A sum of GESME over all quants is what is there, not what can be picked",
        "RC26": f" {'is' if one else 'are'} on more than one shipment item ({a}). A sum of delivery weights, or a count of deliveries, over shipment items counts {'it' if one else 'them'} once per item: count deliveries from the delivery tables",
        "RC27": f" {'is' if one else 'are'} another handling unit ({a}), not a material. A count of rows is not a count of packed materials: use the items that name a material for quantities",
        "RC28": f" {'is' if one else 'are'} used by more than one material or plant ({a}). A join on the batch number alone mixes {'them' if not one else 'its batches'}: join on the material and the plant as well",
        "RC29": f" {'is a credit' if one else 'are credits'} ({a} is H, A or L): the sender's side of an allocation or a settlement. Over all objects together {'it offsets a debit' if one else 'they offset debits'}: look at the sign of the amounts in your rows before you add",
        "RC30": f" {'has' if one else 'have'} another currency in {a} than in {b}. WOGBTR and WTGBTR are different sums there: add WKGBTR, or group by the currency",
        "RC31": f" {'has' if one else 'have'} a credit account in more than one credit segment. A sum of CREDIT_LIMIT per partner adds the segments: say which segment a limit is for",
        "RC32": f" {'is' if one else 'are'} blocked ({a}). A limit on a blocked account is not credit the partner can use",
    }[rule]
