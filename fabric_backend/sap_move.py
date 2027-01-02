"""SAPMIG1 (2 January 2027): a move from SAP ERP (ECC) to SAP S/4HANA, seen from the tables that landed in Fabric. Behind the
operator switch KRUSGRAPH_SAP_MOVE (off by default: every answer is as before).

Krusgraph does not move the SAP system. The SAP project does that with SAP's own tools. This module works on the two
copies a company has in Fabric, the old system's tables in one schema and the new system's in another, and answers
three questions inside tools that exist already (no new tool, no new argument, no changed description):

| Question | Where | What it reads |
|---|---|---|
| Which old table and column became which new one? | `sap_pack_draft` with `schema="<old>+<new>"` adds `sap_move` | names and types only |
| Do old and new hold the same counts and totals? | `validate_plan` with the same schema adds `sap_move` | counts and sums, one statement per table and side |
| Which reports read a table the move changes? | `lineage` on the old schema adds `sap_move` | the item definitions lineage reads already |

The first schema named is the old system, the second the new one; the answer says so, and says when the tables look the
other way round. With one schema, or with the switch off, nothing is added.

**The mapping** (sap_move_data/ecc_to_s4.json). Every row is what a section of SAP's Simplification List for SAP S/4HANA
states, with the section, the PDF and the read date, and one of seven kinds: same, renamed, merged, split, gone, now a
view, changed meaning. A row is applied to the two schemas by table name (`sap_pack.table_name`: `bronze.sap_VBAK` is
VBAK). What no section read states is not in the file.

**Custom tables and fields.** SAP's own conversion check looks at customer fields in the namespaces Z* and Y*. A table
whose name starts with Z or Y, and a column that starts with ZZ or YY, is listed as needing a person: no public page
says what it became. (Not every column that starts with Z is a customer's: SAP's own ZAEHK is a key field of KONV.)

**The comparison.** Per company code, fiscal year and currency where the tables have those columns; amounts of two
currencies, and quantities of two units, are never added. Each side has its own rule, and the answer states it:

| Check | Old side | New side |
|---|---|---|
| documents | rows of BKPF | rows of BKPF |
| ledger_lines | BSEG: DMBTR has no sign, SHKZG = H is taken as minus | ACDOCA: HSL carries its sign; each ledger (RLDNR) is compared on its own; rows without a document number are left out |
| material_documents | MSEG: MENGE has no sign, SHKZG = H is taken as minus, per base unit | MATDOC: the same, document lines only (RECORD_TYPE = MDOC) |
| conditions | rows and documents of KONV | rows and documents of PRCD_ELEMENTS |
| same_tables | rows, and the pack's amount per currency, of a table both schemas have | the same |

A group is `equal`, `differs by rounding size` (the same number of rows and at most a cent per row apart), `differs`,
`only in old` or `only in new`. The answer lists what may differ for a good reason (rows archived or left behind on
purpose, rounding, what was posted after the cut-over day, a second ledger) and what a person must decide. It never says
that a move is right or finished: equal counts and totals do not show that.

The sign rules are the SAP pack's (BSEG and ACDOCA) and the inventory module's (MSEG and MATDOC); the correspondence of
the amount fields is the Simplification List's (section 15.5). Nothing here was run against an SAP system or a Fabric
workspace: docs/LIVE-TEST.md says so.
"""
from __future__ import annotations

import json
import os
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

FLAG = "KRUSGRAPH_SAP_MOVE"
_ON = {"1", "true", "yes", "on"}
FILE = Path(__file__).parent / "sap_move_data" / "ecc_to_s4.json"
MAX_ROWS = 12                    # groups shown per check and ledger; the rest are counted, and the answer says so
MAX_TABLES = 12                  # tables of the same name compared; the rest are named as left out
MAX_LISTED = 40                  # names in any list of the mapping's answer
CENT = Decimal("0.01")
WHAT = ("Krusgraph does not move the SAP system. It reads the tables that landed in Fabric from the old and the new system and says what changed, "
        "what a report or a link must become, and whether counts and totals agree.")
NOT_A_VERDICT = ("Counts and totals only. Equal numbers do not show that a move is right or finished: a value can change and another change back, "
                 "and what was left behind on purpose is a decision, not a number.")
MAY_DIFFER = [
    "Rows archived, or left in the old system on purpose: a year that is only in the old schema is a decision about history, not a loss.",
    "Rounding: amounts were converted or stored with another length. A group with the same number of rows and at most a cent per row apart is marked.",
    "The cut-over day: what was posted in the old system after its last copy, or in the new system after it went live, is on one side only.",
    "A second ledger: the new system holds a row per ledger. Compare one ledger, never the sum of all.",
    "The copy itself: a table that landed later, or was filtered when it was copied, differs without the SAP move being the cause.",
]
_CHANGED = ("renamed", "merged", "split", "gone", "now a view")


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


@lru_cache(maxsize=None)
def _file() -> str:
    return FILE.read_text(encoding="utf-8")


def mapping() -> dict:
    """The mapping file as it is, whichever switch is on (what the tests and the documentation read)."""
    return json.loads(_file())


def _norm(name: str) -> str:
    return "".join(ch for ch in str(name).upper() if ch.isalnum())


def _sap_name(table: str) -> str:
    from . import sap_pack
    return _norm(sap_pack.table_name(str(table).split(".", 1)[-1]))


def sides(schema) -> tuple[str, str] | None:
    """(old, new): the two schemas of a combined plan in the order they were named; None for any other plan."""
    from . import multi_schema
    names = multi_schema.parts(getattr(schema, "schema", schema))
    return (names[0], names[1]) if len(names) == 2 else None


def _index(schema) -> dict[str, dict[str, str]]:
    """{schema part: {SAP name: the plan's table}} of a combined plan. The first table of a name wins."""
    from . import multi_schema
    out: dict[str, dict[str, str]] = {}
    for t in schema:
        part = multi_schema.split(schema.schema, t.name)[0]
        out.setdefault(part, {}).setdefault(_sap_name(t.name), t.name)
    return out


def _cols(schema, table: str) -> dict[str, str]:
    from .prefixed_names import plain
    return {plain(table, c).upper(): c for c in schema[table].column_names}


def _sources(m: dict, ids: list[str]) -> list[dict]:
    return [{"title": m["sources"][i]["title"], "url": m["sources"][i]["url"], "fetched": m["sources"][i]["fetched"]} for i in ids]


def _looks_new(names: dict[str, str]) -> bool:
    return bool({"ACDOCA", "MATDOC", "PRCDELEMENTS"} & set(names))


def _order_note(old: str, new: str, idx: dict) -> str:
    said = f"{old} is read as the old system and {new} as the new one, in the order the schemas were named."
    if _looks_new(idx.get(old, {})) and not _looks_new(idx.get(new, {})):
        return said + f" {old} has tables only SAP S/4HANA has and {new} has none: name the schemas the other way round if that is wrong."
    return said


# ------------------------------------------------------------------------------------------------ the mapping, applied
def _state(kind: str, old_found: list[str], new_found: list[str], again: list[str]) -> str:
    if kind in ("gone", "now a view"):
        if again:
            return ("found in the new schema under the old name: look whether it is a landed backup table or the result of SAP's view"
                    if kind == "now a view" else "found in the new schema although SAP names it as eliminated: look at what was copied")
        if not old_found:
            return "only the new side is found"
        return "in the old schema only, as SAP describes" if not new_found else "the old name is not in the new schema; what replaces it is"
    if old_found and new_found:
        return "old and new both found"
    if old_found:
        return "old found; what replaces it is not in the new schema (not landed, or not moved)"
    return "only the new side is found"


def _custom(schema, idx: dict, old: str, new: str, m: dict) -> dict:
    """Tables that start with Z or Y, and columns that start with ZZ or YY: named, never mapped."""
    heirs: dict[str, dict[str, list[str]]] = {old: {}, new: {}}            # where a table's rows are on the other side
    for r in m["rows"]:
        for o in r["old"]:
            for n in r["new"]:
                heirs[old].setdefault(_norm(o), []).append(_norm(n))
                heirs[new].setdefault(_norm(n), []).append(_norm(o))
    tables, columns = [], []
    for part, other in ((old, new), (new, old)):
        for name, t in sorted(idx.get(part, {}).items()):
            if name[:1] in ("Z", "Y"):
                tables.append({"schema": part, "table": t, "in_the_other_schema": name in idx.get(other, {})})
                continue
            for plain_name, c in sorted(_cols(schema, t).items()):
                if plain_name[:2] not in ("ZZ", "YY"):
                    continue
                places = [name] + heirs[part].get(name, [])
                there = [idx[other][p] for p in dict.fromkeys(places) if p in idx.get(other, {}) and plain_name in _cols(schema, idx[other][p])]
                columns.append({"schema": part, "table": t, "column": c, "found_in_the_other_schema": there or "no"})
    return {"tables": tables[:MAX_LISTED], "columns": columns[:MAX_LISTED],
            **({"left_out": f"{max(0, len(tables) - MAX_LISTED)} table(s) and {max(0, len(columns) - MAX_LISTED)} column(s) more"}
               if len(tables) > MAX_LISTED or len(columns) > MAX_LISTED else {}),
            "note": "These need a person. A table that starts with Z or Y and a column that starts with ZZ or YY is the customer's own; no public "
                    "page says what it became. SAP writes that a customer field appended to VBUK, VBUP or KONV is only carried over when the "
                    "customer added it to the new structure under the same name."}


def _same_name(plan, idx: dict, old: str, new: str) -> list[dict]:
    """Tables both schemas have: columns on one side only, types that differ, and the key the plan gave each side."""
    out = []
    for name in sorted(set(idx.get(old, {})) & set(idx.get(new, {}))):
        a, b = idx[old][name], idx[new][name]
        ca, cb = _cols(plan.schema, a), _cols(plan.schema, b)
        types = lambda t: {c.name: c.data_type for c in plan.schema[t].columns}
        ta, tb = types(a), types(b)
        changed = [{"column": c, "old": ta[ca[c]], "new": tb[cb[c]]} for c in sorted(set(ca) & set(cb)) if ta[ca[c]] != tb[cb[c]]]
        ka, kb = plan.keys.get(a), plan.keys.get(b)
        key = lambda k: [str(c).upper() for c in (k[0] if k else [])]
        row = {"table": name, "only_in_old": sorted(set(ca) - set(cb))[:MAX_LISTED], "only_in_new": sorted(set(cb) - set(ca))[:MAX_LISTED],
               "type_differs": changed[:MAX_LISTED]}
        if key(ka) != key(kb):
            row["key"] = {"old": key(ka), "new": key(kb), "note": "the plan gave the two sides different keys: decide which holds"}
        if row["only_in_old"] or row["only_in_new"] or row["type_differs"] or "key" in row:
            out.append(row)
    return out


def draft(plan, force: bool = False) -> dict | None:
    """The mapping applied to a plan over two schemas, for sap_pack_draft. None with the switch off or another plan.
    `force` is for the demo and the documentation, which show the answer whatever the environment says."""
    if not (force or on()):
        return None
    pair = sides(plan.schema)
    if pair is None:
        return None
    old, new = pair
    idx, m = _index(plan.schema), mapping()
    o, n = idx.get(old, {}), idx.get(new, {})
    rows, unused = [], []
    for r in m["rows"]:
        old_found = [o[_norm(x)] for x in r["old"] if _norm(x) in o]
        new_found = [n[_norm(x)] for x in r["new"] if _norm(x) in n]
        again = [n[_norm(x)] for x in r["old"] if _norm(x) in n and x not in r["new"]]
        cols = []
        for c in r.get("columns", []):
            hits = {}
            for side, names, spec in (("old", o, c["old"]), ("new", n, c["new"])):
                if not spec:
                    continue
                table, _, column = spec.rpartition(".")
                where = [names[_norm(table)]] if table and _norm(table) in names else ([] if table else list(names.values()))
                hits[side] = [f"{t}.{_cols(plan.schema, t)[column]}" for t in where if column in _cols(plan.schema, t)][:6]
            if any(hits.values()) or (r["old"] or r["new"]) and (old_found or new_found):
                cols.append({**c, "found": hits})
        if not (old_found or new_found or again or any(x["found"].get("old") or x["found"].get("new") for x in cols)):
            unused.append(r["id"])
            continue
        rows.append({"id": r["id"], "kind": r["kind"], "old": r["old"], "new": r["new"],
                     "found": {"old": old_found, "new": new_found, **({"old_name_in_new": again} if again else {})},
                     "state": _state(r["kind"], old_found, new_found, again) if r["old"] or r["new"] else "applies to every table with the field",
                     "what": r["what"], "plan": r["plan"], "reports": r["reports"], **({"columns": cols} if cols else {}),
                     "sources": _sources(m, r["sources"])})
    changed = {_norm(x): r for r in m["rows"] if r["kind"] in _CHANGED for x in r["old"]}
    links = []
    for rel in list(plan.relationships):
        for end in (rel.source, rel.target):
            r = changed.get(_sap_name(end))
            if r is not None and end in o.values():
                links.append({"link": f"{rel.source}.{'+'.join(rel.source_cols)} -> {rel.target}", "because": f"{_sap_name(end)} is {r['kind']}",
                              "row": r["id"], "becomes": r["new"] or "nothing of that name"})
                break
    filters = [f"{t}.{c}" for t in o.values() for p, c in sorted(_cols(plan.schema, t).items()) if p.startswith("VBTYP")]
    custom = _custom(plan.schema, idx, old, new, m)
    decisions = [_order_note(old, new, idx)]
    if custom["tables"] or custom["columns"]:
        decisions.append(f"What each of the {len(custom['tables'])} custom table(s) and {len(custom['columns'])} custom field(s) became: see custom.")
    if links:
        decisions.append(f"{len(links)} link(s) of the old plan end in a table the move changed: say what each becomes (plan.links_to_rework).")
    if filters:
        decisions.append("Whether a filter on the document category still picks the same documents: the field is longer in the new system.")
    if any(r["id"] == "fi_line_items" for r in rows):
        decisions.append("Which ledger of the new system the old ledger is compared with, and which new field holds the second and third currency.")
    if any(r["id"] == "business_partner" for r in rows):
        decisions.append("Whether reports keep the customer and supplier number or move to the business partner number.")
    return {"what": WHAT, "old_schema": old, "new_schema": new, "status": m["status_note"], "kinds": m["kinds"], "rows": rows,
            "rows_not_in_your_schemas": {"count": len(unused), "ids": unused,
                                         "note": "rows of the mapping whose tables are in neither schema; they are in the file, not here"},
            "same_name_tables": _same_name(plan, idx, old, new),
            "plan": {"links_to_rework": links[:MAX_LISTED], "filters_to_check": filters[:MAX_LISTED],
                     **({"left_out": f"{len(links) - MAX_LISTED} link(s) more"} if len(links) > MAX_LISTED else {})},
            "custom": custom, "decisions": decisions,
            "next": f'validate_plan with schema="{old}+{new}" counts both sides and compares them; lineage on {old} names the reports that read a changed table.',
            "never": NOT_A_VERDICT}


def with_draft(out: dict, plan) -> dict:
    """sap_pack_draft's answer with `sap_move` (a plan of two schemas) and `sap_bw` (tables named as SAP BW names them) first;
    the answer itself with the switch off, or when neither applies."""
    from . import sap_bw
    moved, bw = draft(plan), sap_bw.draft(plan)
    if moved is None and bw is None:
        return out
    return {**({"sap_move": moved} if moved is not None else {}), **({"sap_bw": bw} if bw is not None else {}), **out}


# ------------------------------------------------------------------------------------------------ the reports that read it
def reports(edges: list[dict]) -> dict | None:
    """For lineage on the old schema: the items that read a table the move changes, with the mapping's row. None with the
    switch off or when no such table is read. `edges` are lineage's own: {table, kind, object, via, certain}."""
    if not on():
        return None
    m = mapping()
    by = {_norm(x): r for r in m["rows"] if r["kind"] != "same" for x in r["old"] if x not in r["new"] or r["kind"] == "changed meaning"}
    out: dict[str, dict] = {}
    for e in edges or []:
        r = by.get(_sap_name(e["table"]))
        if r is None:
            continue
        row = out.setdefault(e["table"], {"table": e["table"], "kind": r["kind"], "becomes": r["new"] or "nothing of that name", "row": r["id"],
                                          "reports": r["reports"], "read_by": [], "sources": _sources(m, r["sources"])})
        row["read_by"].append({"kind": e["kind"], "object": e["object"], "via": e["via"], "certain": e["certain"]})
    if not out:
        return None
    return {"what": "Items that read a table the move from SAP ERP to SAP S/4HANA changes. Each must be pointed at what the table became, by a person.",
            "tables": list(out.values()), "never": NOT_A_VERDICT}


# ------------------------------------------------------------------------------------------------ the comparison
def _num(v) -> Decimal | None:
    if v is None:
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _key(row: dict, names: list[str]) -> tuple:
    out = []
    for g in names:
        v = row.get(g)
        v = "" if v is None else str(v).strip().upper()
        out.append(v.lstrip("0") or v if g == "year" else v)
    return tuple(out)


def _groups(execute, sql: str, names: list[str], measures: list[str]) -> dict[tuple, dict]:
    out: dict[tuple, dict] = {}
    for r in execute(sql):
        r = {str(k).lower(): v for k, v in r.items()}
        out[_key(r, names)] = {"rows": int(r.get("n") or 0), **{x: _num(r.get(x)) for x in measures}}
    return out


def _compare(a: dict[tuple, dict], b: dict[tuple, dict], names: list[str], measures: list[str], counts: tuple[str, ...] = (),
             rows_decide: bool = True) -> dict:
    """Old groups against new ones: the state of each, and the rows to show (what differs first). `counts` are measures that
    must be the same number; with rows_decide off the number of rows is shown but does not decide (the ledger's lines)."""
    states = {"equal": 0, "differs by rounding size": 0, "differs": 0, "only in old": 0, "only in new": 0}
    rows = []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k), b.get(k)
        if x is None or y is None:
            state = "only in new" if x is None else "only in old"
        else:
            same_rows = (x["rows"] == y["rows"] or not rows_decide) and all(x[c] == y[c] for c in counts)
            gaps = [abs((x[m] or Decimal(0)) - (y[m] or Decimal(0))) for m in measures if m not in counts]
            if same_rows and all(g < CENT / 2 for g in gaps):
                state = "equal"
            elif same_rows and all(g <= CENT * max(1, x["rows"]) for g in gaps):
                state = "differs by rounding size"
            else:
                state = "differs"
        states[state] += 1
        show = lambda side: None if side is None else {"rows": side["rows"], **{m: (None if side[m] is None else str(side[m])) for m in measures}}
        rows.append((state == "equal", {**dict(zip(names, k)), "state": state, "old": show(x), "new": show(y)}))
    rows.sort(key=lambda p: p[0])
    shown = [r for _, r in rows[:MAX_ROWS]]
    out = {"groups": len(rows), "states": {k: v for k, v in states.items() if v}, "rows": shown}
    if len(rows) > MAX_ROWS:
        rest = [r for _, r in rows[MAX_ROWS:]]
        out["left_out"] = (f"{len(rest)} group(s) not shown, of which {sum(1 for r in rest if r['state'] != 'equal')} not equal; "
                           "tables=[...] in validate_plan narrows the comparison")
    return out


def _select(d, schema: str, table: str, groups: list[tuple[str, str]], measures: list[tuple[str, str]], where: str = "", join: str = "") -> str:
    by = ", ".join(expr for _, expr in groups)
    cols = ", ".join([f"{expr} AS {name}" for name, expr in groups] + [f"{d.count}(*) AS n"] + [f"{expr} AS {name}" for name, expr in measures])
    return f"SELECT {cols} FROM {d.table(schema, table)} AS s{join}{' WHERE ' + where if where else ''}" + (f" GROUP BY {by}" if by else "")


def _check_documents(plan, d, execute, o, n) -> dict | None:
    if "BKPF" not in o or "BKPF" not in n:
        return None
    sql, names = {}, ["company_code", "year"]
    for side, t in (("old", o["BKPF"]), ("new", n["BKPF"])):
        c = _cols(plan.schema, t)
        if not {"BUKRS", "GJAHR"} <= set(c):
            return {"check": "documents", "not_compared": f"{t} lacks BUKRS or GJAHR"}
        sql[side] = _select(d, plan.schema.schema, t, [("company_code", "s." + d.quote(c["BUKRS"])), ("year", "s." + d.quote(c["GJAHR"]))], [])
    return {"check": "documents", "old_table": o["BKPF"], "new_table": n["BKPF"], "grouped_by": names,
            "rules": {"old": "rows of the document header table", "new": "rows of the document header table"},
            **_compare(_groups(execute, sql["old"], names, []), _groups(execute, sql["new"], names, []), names, []), "sql": sql}


def _check_ledger(plan, d, execute, o, n) -> dict | None:
    if "BSEG" not in o or "ACDOCA" not in n:
        return None
    q, s = d.quote, plan.schema.schema
    a, b = _cols(plan.schema, o["BSEG"]), _cols(plan.schema, n["ACDOCA"])
    need_a, need_b = {"BUKRS", "GJAHR", "BELNR", "DMBTR", "SHKZG"}, {"RLDNR", "RBUKRS", "GJAHR", "BELNR", "HSL"}
    if not need_a <= set(a) or not need_b <= set(b):
        lacks = sorted(need_a - set(a)) + sorted(need_b - set(b))
        return {"check": "ledger_lines", "not_compared": f"column(s) not found: {', '.join(lacks)}"}
    names = ["company_code", "year"]
    amount = f"s.{q(a['DMBTR'])}"
    measures = ["documents", "signed_total", "absolute_total"]
    old_sql = _select(d, s, o["BSEG"], [("company_code", f"s.{q(a['BUKRS'])}"), ("year", f"s.{q(a['GJAHR'])}")],
                      [("documents", f"COUNT(DISTINCT s.{q(a['BELNR'])})"),
                       ("signed_total", f"SUM(CASE WHEN UPPER(LTRIM(RTRIM(s.{q(a['SHKZG'])}))) = 'H' THEN -{amount} ELSE {amount} END)"),
                       ("absolute_total", f"SUM(ABS({amount}))")])
    cur = f"s.{q(b['RHCUR'])}" if "RHCUR" in b else "''"
    new_sql = _select(d, s, n["ACDOCA"], [("ledger", f"s.{q(b['RLDNR'])}"), ("company_code", f"s.{q(b['RBUKRS'])}"), ("year", f"s.{q(b['GJAHR'])}"),
                                          ("currency", cur)],
                      [("documents", f"COUNT(DISTINCT s.{q(b['BELNR'])})"), ("signed_total", f"SUM(s.{q(b['HSL'])})"),
                       ("absolute_total", f"SUM(ABS(s.{q(b['HSL'])}))")], where=f"LTRIM(RTRIM(s.{q(b['BELNR'])})) <> ''")
    old = _groups(execute, old_sql, names, measures)
    ledgers: dict[str, dict[tuple, dict]] = {}
    currencies: dict[tuple, set] = {}
    for r in execute(new_sql):
        r = {str(k).lower(): v for k, v in r.items()}
        k = _key(r, names)
        into = ledgers.setdefault(str(r.get("ledger") or "").strip(), {})
        currencies.setdefault(k, set()).add(str(r.get("currency") or "").strip())
        if k in into:                                    # a company code with two currencies in HSL: never added
            into[k] = {"rows": into[k]["rows"] + int(r.get("n") or 0), "documents": None, "signed_total": None, "absolute_total": None}
        else:
            into[k] = {"rows": int(r.get("n") or 0), **{x: _num(r.get(x)) for x in measures}}
    mixed = sorted(k for k, v in currencies.items() if len(v) > 1)
    per = []
    for ledger in sorted(ledgers):
        got = _compare(old, ledgers[ledger], names, measures, counts=("documents",), rows_decide=False)
        for row in got["rows"]:
            row["currency"] = ", ".join(sorted(currencies.get(_key(row, names), {""}))) or "not named"
        per.append({"ledger": ledger, **got})
    out = {"check": "ledger_lines", "old_table": o["BSEG"], "new_table": n["ACDOCA"], "grouped_by": names + ["currency"],
           "rules": {"old": "BSEG.DMBTR is the amount in company code currency without a sign: a line with SHKZG = H is taken as minus. The currency "
                            "is the company code's own and is not a column of BSEG.",
                     "new": "ACDOCA.HSL is the amount in company code currency with its sign (RHCUR names the currency). Each ledger (RLDNR) is "
                            "compared on its own. Rows without a document number are left out.",
                     "rows": "The number of lines may differ for a good reason (the new system can split or sum up lines); the documents and the "
                             "absolute total are the numbers to look at."},
           "ledgers": per, "sql": {"old": old_sql, "new": new_sql}}
    if len(per) > 1:
        out["several_ledgers"] = (f"The new side has {len(per)} ledgers ({', '.join(x['ledger'] or '(blank)' for x in per)}). A sum over all of them "
                                  "counts a posting once per ledger: a person says which ledger the old one is compared with.")
    if mixed:
        out["several_currencies"] = f"{len(mixed)} group(s) have more than one company code currency on the new side: their totals are not added."
    return out


def _check_material(plan, d, execute, o, n) -> dict | None:
    if "MSEG" not in o or "MATDOC" not in n:
        return None
    q, s = d.quote, plan.schema.schema
    names, sql, got = ["year", "unit"], {}, {}
    for side, t in (("old", o["MSEG"]), ("new", n["MATDOC"])):
        c = _cols(plan.schema, t)
        if not {"MJAHR", "MEINS", "MENGE", "SHKZG"} <= set(c):
            return {"check": "material_documents", "not_compared": f"{t} lacks one of MJAHR, MEINS, MENGE, SHKZG"}
        qty = f"s.{q(c['MENGE'])}"
        where = f"UPPER(LTRIM(RTRIM(s.{q(c['RECORD_TYPE'])}))) = 'MDOC'" if side == "new" and "RECORD_TYPE" in c else ""
        sql[side] = _select(d, s, t, [("year", f"s.{q(c['MJAHR'])}"), ("unit", f"s.{q(c['MEINS'])}")],
                            [("signed_quantity", f"SUM(CASE WHEN UPPER(LTRIM(RTRIM(s.{q(c['SHKZG'])}))) = 'H' THEN -{qty} ELSE {qty} END)"),
                             ("absolute_quantity", f"SUM(ABS({qty}))")], where=where)
        got[side] = _groups(execute, sql[side], names, ["signed_quantity", "absolute_quantity"])
    return {"check": "material_documents", "old_table": o["MSEG"], "new_table": n["MATDOC"], "grouped_by": names,
            "rules": {"old": "MSEG.MENGE is the quantity in the base unit (MEINS) without a sign: a line with SHKZG = H is taken as minus.",
                      "new": "MATDOC holds header and item in one row. Only document lines are counted (RECORD_TYPE = MDOC, where the column is "
                             "there); MENGE and SHKZG are read as on the old side.",
                      "units": "Quantities of two units are never added: each unit is a group of its own."},
            **_compare(got["old"], got["new"], names, ["signed_quantity", "absolute_quantity"]), "sql": sql}


def _check_conditions(plan, d, execute, o, n) -> dict | None:
    if "KONV" not in o or "PRCDELEMENTS" not in n:
        return None
    sql, got = {}, {}
    for side, t in (("old", o["KONV"]), ("new", n["PRCDELEMENTS"])):
        c = _cols(plan.schema, t)
        if "KNUMV" not in c:
            return {"check": "conditions", "not_compared": f"{t} lacks KNUMV"}
        sql[side] = _select(d, plan.schema.schema, t, [], [("documents", f"COUNT(DISTINCT s.{d.quote(c['KNUMV'])})")])
        got[side] = _groups(execute, sql[side], [], ["documents"])
    return {"check": "conditions", "old_table": o["KONV"], "new_table": n["PRCDELEMENTS"], "grouped_by": [],
            "rules": {"old": "rows of KONV, and the number of documents they belong to (KNUMV)",
                      "new": "rows of PRCD_ELEMENTS, and the number of documents they belong to (KNUMV)"},
            **_compare(got["old"], got["new"], [], ["documents"], counts=("documents",)), "sql": sql}


_SPECIAL = ("BKPF", "BSEG", "ACDOCA", "MSEG", "MKPF", "MATDOC", "KONV", "PRCDELEMENTS")


def _check_same(plan, d, execute, o, n, keep) -> tuple[list[dict], list[str]]:
    """Every other table both schemas have: rows per company code and year where it has them, and the pack's first amount per currency."""
    from . import sap_pack
    pack = sap_pack.load("sap")["tables"]
    by_norm = {_norm(k): v for k, v in pack.items()}
    names = [x for x in sorted(set(o) & set(n)) if x not in _SPECIAL and (keep is None or o[x] in keep or n[x] in keep)]
    out = []
    for name in names[:MAX_TABLES]:
        a, b = _cols(plan.schema, o[name]), _cols(plan.schema, n[name])
        both = set(a) & set(b)
        grouped = [(g, c) for g, c in (("company_code", "BUKRS"), ("year", "GJAHR")) if c in both]
        amount = next((x for x in by_norm.get(name, {}).get("amounts", []) if x["column"] in both and x["currency"] in both), None)
        if amount:
            grouped.append(("currency", amount["currency"]))
        labels = [g for g, _ in grouped]
        sql, got = {}, {}
        for side, t, c in (("old", o[name], a), ("new", n[name], b)):
            sql[side] = _select(d, plan.schema.schema, t, [(g, f"s.{d.quote(c[col])}") for g, col in grouped],
                                [("total", f"SUM(s.{d.quote(c[amount['column']])})")] if amount else [])
            got[side] = _groups(execute, sql[side], labels, ["total"] if amount else [])
        out.append({"check": "same_tables", "table": name, "old_table": o[name], "new_table": n[name], "grouped_by": labels,
                    "rules": {"both": f"rows{', and ' + amount['column'] + ' added up per ' + amount['currency'] if amount else ''}; "
                                      "a table without a currency column has its rows counted only"},
                    **_compare(got["old"], got["new"], labels, ["total"] if amount else []), "sql": sql})
    return out, names[MAX_TABLES:]


def section(plan, execute, keep=None, force: bool = False) -> dict | None:
    """The comparison of old and new for validate_plan, on a plan over two schemas. None with the switch off, without a
    connection, or for another plan. `keep` is validate_plan's tables= (the plan's own table names)."""
    if not (force or on()) or execute is None:
        return None
    pair = sides(plan.schema)
    if pair is None:
        return None
    old, new = pair
    from .dialects import of
    from .propose import error_text
    d, idx = of(execute), _index(plan.schema)
    o, n = idx.get(old, {}), idx.get(new, {})
    checks, left = [], []
    for name, fn in (("documents", _check_documents), ("ledger_lines", _check_ledger), ("material_documents", _check_material),
                     ("conditions", _check_conditions)):
        try:
            got = fn(plan, d, execute, o, n)
        except Exception as e:  # noqa: BLE001 - one check that cannot be counted must not hide the others
            got = {"check": name, "not_compared": error_text(e)}
        if got:
            checks.append(got)
    try:
        same, left = _check_same(plan, d, execute, o, n, keep)
        checks += same
    except Exception as e:  # noqa: BLE001
        checks.append({"check": "same_tables", "not_compared": error_text(e)})
    states: dict[str, int] = {}
    for c in checks:
        for part in c.get("ledgers", [c]):
            for k, v in part.get("states", {}).items():
                states[k] = states.get(k, 0) + v
    decisions = [_order_note(old, new, idx)]
    ledger = next((c for c in checks if c.get("check") == "ledger_lines" and "ledgers" in c), None)
    if ledger and len(ledger["ledgers"]) > 1:
        decisions.append("Which ledger of the new system the old ledger is compared with.")
    if states.get("only in old"):
        decisions.append(f"{states['only in old']} group(s) are only in the old schema: say whether that history was meant to move.")
    if states.get("only in new"):
        decisions.append(f"{states['only in new']} group(s) are only in the new schema: say whether they were posted after the cut-over day.")
    if states.get("differs"):
        decisions.append(f"{states['differs']} group(s) differ by more than rounding: each needs a reason a person accepts, or a correction.")
    if states.get("differs by rounding size"):
        decisions.append(f"{states['differs by rounding size']} group(s) differ by rounding size: say whether that is accepted.")
    if left:
        decisions.append(f"{len(left)} table(s) both schemas have were not compared (more than {MAX_TABLES}): {', '.join(left[:MAX_LISTED])}. "
                         "Name them in tables=[...] to compare them.")
    if not checks:
        return {"what": WHAT, "old_schema": old, "new_schema": new, "checks": [], "never": NOT_A_VERDICT,
                "note": "No table of the old schema has a counterpart in the new one that this comparison knows. sap_pack_draft with the same schema lists what was found."}
    return {"what": WHAT, "old_schema": old, "new_schema": new,
            "summary": ("groups compared: " + ", ".join(f"{k} {v}" for k, v in states.items())) if states else "nothing could be compared",
            "checks": checks, "may_differ_for_a_good_reason": MAY_DIFFER, "decisions": decisions,
            **({"tables_left_out": left} if left else {}), "never": NOT_A_VERDICT}
