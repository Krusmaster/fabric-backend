"""SAPMORE2 (2 January 2027): three more modules of the SAP pack, behind the same operator switch as the others,
KRUSGRAPH_SAP_MODULES (off by default: the pack, its counts, its manifest and every answer stay as before).

| Module | Tables | File |
|---|---|---|
| projects | PROJ, PRPS (project definition and WBS elements of the Project System; networks are the orders in AUFK) | sap_module_data/more/projects.json |
| planning | EBAN, which the pack's purchasing module already holds: this adds the link from a requisition item to the purchase order item it names, the traps and three row checks | sap_module_data/more/planning.json |
| foreign_trade | EIKP, EIPO (foreign trade data of SAP ERP on deliveries, billing documents and purchase orders) | sap_module_data/more/foreign_trade.json |

The files follow packs/pack.schema.json and are beside SAPMORE1's four. Every table, key and link names a public page of
SAP Help Portal read on 2 January 2027. What no page read states is left out and read by the general rules, as any unknown
table is: the keys of PRHI, PRTE, MLST, RPSCO, BPGE, BPJA, PLAF, PBIM, PBED, MDKP, MDTB, EBKN, EIUV, VEDA, QMFE, the tables
of Advanced Returns Management (MSR_D_HEAD) and of SAP Global Trade Services (/SAPSLL/CUHD, /SAPSLL/CUIT) among them.
The keys of PROJ and PRPS are in the pack although SAP's pages identify a row by these fields without calling them
the key: each table's note says so. A cost line finds its WBS element or order by the object number (COEP.OBJNR equals
PRPS.OBJNR or AUFK.OBJNR); that is not a link of the pack, because the column names every kind of object and the object
number is not the key of either table. Nothing here was checked against an SAP system: a pack is a suggestion with a
source, and validate_plan counts it in the rows.

**Row checks** (in validate_plan's `row_checks`, with KRUSGRAPH_ROW_CHECKS as well; counts only, one statement per rule):

| Rule | Table | What is counted |
|---|---|---|
| RC33 | PRPS | WBS elements that are statistical (XSTAT) |
| RC34 | PRPS | WBS elements that are not account assignment elements (BELKZ empty): nothing is booked on them |
| RC35 | PROJ | Projects without a planned finish (PLSEZ): they cannot be late against a date |
| RC36 | EBAN | Requisition items that are deleted (LOEKZ) and still rows |
| RC37 | EBAN | Items closed (EBAKZ) with less ordered than asked for (BSMNG, MENGE): the rest was given up |
| RC38 | EBAN | Items ordered in part (BSMNG above zero and below MENGE; not deleted or closed where LOEKZ and EBAKZ are there): a status filter does not find them |
| RC39 | EIPO | Foreign trade items without a commodity code (STAWN) |
| RC40 | EIKP | Foreign trade headers that are not complete (AUSOK empty) |
| RC41 | EIPO | Items without a statistical value (GRWRT is zero): a delivery has none until it is invoiced |
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "sap_module_data" / "more"
FILES = ("projects", "planning", "foreign_trade")
# rule: (pack table, kind, columns the rule needs, what a row is called)
_SPEC = {
    "RC33": ("PRPS", "set", ("XSTAT",), "WBS elements"),
    "RC34": ("PRPS", "unset", ("BELKZ",), "WBS elements"),
    "RC35": ("PROJ", "no_date", ("PLSEZ",), "projects"),
    "RC36": ("EBAN", "set", ("LOEKZ",), "requisition items"),
    "RC37": ("EBAN", "closed_short", ("EBAKZ", "BSMNG", "MENGE"), "requisition items"),
    "RC38": ("EBAN", "part", ("BSMNG", "MENGE"), "requisition items"),
    "RC39": ("EIPO", "unset", ("STAWN",), "foreign trade items"),
    "RC40": ("EIKP", "unset", ("AUSOK",), "foreign trade headers"),
    "RC41": ("EIPO", "zero", ("GRWRT",), "foreign trade items"),
}
RULES = tuple(_SPEC)


@lru_cache(maxsize=None)
def _files() -> str:
    return json.dumps([json.loads((DIR / f"{n}.json").read_text(encoding="utf-8")) for n in FILES])


def modules() -> list[dict]:
    """The three module files as they are, whichever switch is on (what the tests and the documentation read)."""
    return json.loads(_files())


def extend(pack: dict, have: set) -> None:
    """Adds the three modules to the merged SAP pack, in place. Called by sap_modules.extended right after SAPMORE1's four,
    so only with its switch on and before the first modules: a table or link the pack already has keeps its entry."""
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
        owners = [pack["tables"][t["name"]]["module"] for t in m["tables"]]
        home = m["module"] if m["module"] in owners else owners[0]        # planning's only table is the purchasing module's: its traps are about that
        pack["traps"] += [{**t, "module": home} for t in m["traps"]]


# ------------------------------------------------------------------------------------------------------- row checks
def candidates(by: dict, cols) -> list[dict]:
    """The tables RC33 to RC41 read; `by` and `cols` as in sap_modules.candidates, which calls this with its switch on."""
    out = []
    for (_, p), t in by.items():
        for rule, (table, _kind, names, _what) in _SPEC.items():
            if p == table and (c := cols(t, *names)):
                live = cols(t, "LOEKZ", "EBAKZ") if rule == "RC38" else None           # an item that is deleted or closed is not waiting
                out.append({"rule": rule, "table": t, "column": c[names[0]], "columns": [c[n] for n in names], "live": list(live.values()) if live else []})
    return out


def sql(c: dict, schema: str, d) -> str:
    q, trim = d.quote, lambda x: f"UPPER(LTRIM(RTRIM({x})))"
    kind, names = _SPEC[c["rule"]][1], [q(x) for x in c.get("columns") or [c["column"]]]
    a = names[0]
    unset = lambda x: f"({x} IS NULL OR {trim(x)} = '')"
    if kind == "set":
        hit = f"NOT {unset(a)}"
    elif kind == "unset":
        hit = unset(a)
    elif kind == "no_date":
        hit = f"({a} IS NULL OR {a} < '1900-01-02')"                  # NULL, blank, 00000000 or a placeholder date
    elif kind == "closed_short":
        hit = f"NOT {unset(a)} AND {names[1]} < {names[2]}"
    elif kind == "part":
        hit = " AND ".join([f"{a} > 0 AND {a} < {names[1]}", *(unset(q(x)) for x in c.get("live") or [])])
    else:
        hit = f"({a} IS NULL OR {a} = 0)"
    return f"SELECT {d.count}(*) AS n, SUM(CASE WHEN {hit} THEN 1 ELSE 0 END) AS hits FROM {d.table(schema, c['table'])}"


def words(c: dict, n: int, hits: int) -> str:
    one, t, rule, a = hits == 1, c["table"], c["rule"], c["column"]
    more = (c.get("columns") or [a])[1:]
    head = f"{hits} of {n} {_SPEC[rule][3]} in {t}"
    return head + {
        "RC33": f" {'is' if one else 'are'} statistical ({a}). What is booked there is for information and is booked on another object as well: a sum over all WBS elements counts it beside the real posting",
        "RC34": f" {'is' if one else 'are'} not {'an account assignment element' if one else 'account assignment elements'} ({a} is empty): nothing is booked on {'it' if one else 'them'}. An element without booked values is not a forgotten one: look at the indicator first",
        "RC35": f" {'has' if one else 'have'} no planned finish ({a}). A comparison with today leaves {'it' if one else 'them'} out: {'it' if one else 'they'} cannot be late against a date that is not there",
        "RC36": f" {'is' if one else 'are'} deleted ({a}) and still {'a row' if one else 'rows'}. A count of items, or a sum of what was asked for, includes {'it' if one else 'them'}: leave {'it' if one else 'them'} out of what is waiting",
        "RC37": f" {'is' if one else 'are'} closed ({a}) with less ordered than asked for ({', '.join(more)}). Nobody will order the rest: it was given up, not delivered, so it is neither open nor ordered",
        "RC38": f" {'is' if one else 'are'} ordered in part ({a} is above zero and below {more[0] if more else 'the quantity asked for'}). A filter on the status leaves {'it' if one else 'them'} out of what is open: what is still missing is the difference of the two quantities",
        "RC39": f" {'has' if one else 'have'} no commodity code ({a}). {'It' if one else 'They'} cannot be declared as {'it is' if one else 'they are'}: the code is copied from the material master of the delivering plant when the document is made",
        "RC40": f" {'is' if one else 'are'} not complete ({a} is empty): the foreign trade data did not pass the incompletion check. Which fields the check asks for is your own setting",
        "RC41": f" {'has' if one else 'have'} no statistical value ({a} is zero). A delivery gets its value only when the item is invoiced, so a zero is not free goods: look at whether {'it is' if one else 'they are'} invoiced",
    }[rule]
