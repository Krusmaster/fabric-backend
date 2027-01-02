"""E2E2 (27 December 2026): questions about the rows that a key and a link do not answer, in validate_plan, behind the
operator switch KRUSGRAPH_ROW_CHECKS (off by default: every answer stays as before).

| Rule | Table | What is counted |
|---|---|---|
| RC1 | One with a delete mark (`IsDelete`, `IsDeleted`, `IstGeloescht`, `Borttagen`) | The rows the source marks as deleted, which are still rows here, so a count or a sum includes them |
| RC2 | A history: a valid-from column, a current mark (`IsCurrent`, `Aktuell`) and one link to what it is the history of | The records with more than one current row, which a join on the current row repeats |
| RC3, RC4, RC5, RC6 | SAP's VBRK and BKPF, RBKP, BSEG, ACDOCA | GOLDSUM1: a posting in another currency, a supplier invoice that may be there twice, a document that does not balance; DRAFTSUM1: the same per ledger in ACDOCA (sap_row_checks.py) |
| RC7 to RC12 | SAP's MSEG, MATDOC and /SCWM/ORDIM_C, only with KRUSGRAPH_SAP_MODULES | SAPMOD1: a movement line that takes from stock, a line or a task in another unit, a MATDOC row that is no document line, a cancelled line, a task that moved another quantity than asked for (sap_modules.py) |
| RC13 to RC22 | SAP's AUFK, AFRU, AFVV, QMIH and EQUZ, only with KRUSGRAPH_SAP_MODULES | SAPPLANT1: orders of another kind in the order table, cancelled confirmations, scrap, mixed units, operations and breakdowns without an end, a stop on two notifications, equipment with several time segments (sap_plant.py) |
| RC23 to RC32 | SAP's LTAP, LQUA, VTTP, VEPO, MCHA, COEP and UKMBP_CMS_SGM, only with KRUSGRAPH_SAP_MODULES | SAPMORE1: a transfer order item in another unit or with another quantity than asked for, a quant that is not free to pick, a delivery on several shipment items, a handling unit inside another, a batch number of several materials, a cost line that is a credit or in another currency, a partner with several credit segments, a blocked credit account (sap_modules_more.py) |
| RC33 to RC41 | SAP's PRPS, PROJ, EBAN, EIPO and EIKP, only with KRUSGRAPH_SAP_MODULES | SAPMORE2: a WBS element that is statistical or takes no postings, a project without a planned finish, a requisition item that is deleted, closed with less ordered than asked for, or ordered in part, a foreign trade item without a commodity code or a statistical value, a foreign trade header that is not complete (sap_modules_more2.py) |

The first two read a name and count rows. None changes the plan, a draft or a row. A mark is read as set when it is 1, true,
yes, y, j, ja or x. SAP's deletion flags (`LOEVM`, `LOEKZ`) are not read: they say a record is to be archived, and its
documents still count.

**A drafted sum over several currencies** (answer_query_draft, by name only). When the summed amount has a currency column,
in its own table or its document's header (amounts.label_columns, which the semantic model's measures already follow),
and the query does not group by it, the answer's assumptions say that the total may add several currencies. The query
is not changed.

One statement per table, at most MAX_TABLES of them, inside the call's time budget. Counts only, never a value.
"""
from __future__ import annotations

import os

from .dialects import of as dialect_of

FLAG = "KRUSGRAPH_ROW_CHECKS"
_ON = {"1", "true", "yes", "on"}
MAX_TABLES = 30
DELETED = {"isdelete", "isdeleted", "deleted", "deletedflag", "deleteflag", "isremoved", "istgeloescht", "geloescht",
           "arborttagen", "borttagen", "raderad", "arraderad"}
CURRENT = {"iscurrent", "currentflag", "currentrow", "iscurrentrow", "istaktuell", "aktuell", "araktuell", "gallande"}
SET = ("1", "TRUE", "YES", "Y", "J", "JA", "X")


def on(environ=None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "").strip().lower() in _ON


def _is_set(column: str, d) -> str:
    text = "STRING" if d.name == "databricks" else "NVARCHAR(10)"
    return f"UPPER(LTRIM(RTRIM(CAST({d.quote(column)} AS {text})))) IN ({', '.join(repr(x) for x in SET)})"


def deleted_sql(schema: str, table: str, column: str, d) -> str:
    return f"SELECT {d.count}(*) AS n, SUM(CASE WHEN {_is_set(column, d)} THEN 1 ELSE 0 END) AS hits FROM {d.table(schema, table)}"


def current_sql(schema: str, table: str, column: str, key: list[str], d) -> str:
    ks = ", ".join(d.quote(k) for k in key)
    filled = " AND ".join(f"{d.quote(k)} IS NOT NULL" for k in key)
    return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN c > 1 THEN 1 ELSE 0 END) AS hits FROM (SELECT {ks}, {d.count}(*) AS c "
            f"FROM {d.table(schema, table)} WHERE {_is_set(column, d)} AND {filled} GROUP BY {ks}) AS g")


def deleted_column(t) -> str | None:
    """The table's own deletion mark by its name (DELETED), without the table's column prefix; None without one."""
    from .infer import _norm, _strip_prefix, _table_prefix
    prefix = _table_prefix(t)
    return next((c for c in t.column_names if _norm(_strip_prefix(c, prefix)) in DELETED), None)


def candidates(plan) -> list[dict]:
    """The tables each rule reads, by the names in the plan's schema, in the schema's order."""
    from .infer import _HISTORY, _norm, _table_prefix, _strip_prefix
    from .semantic_model import data_type
    out = []
    for t in plan.schema:
        prefix = _table_prefix(t)
        names = {_norm(_strip_prefix(c, prefix)): c for c in t.column_names}
        mark = deleted_column(t)
        if mark:
            amounts = [c.name for c in t.columns if data_type(c.data_type) in ("decimal", "double")]
            out.append({"rule": "RC1", "table": t.name, "column": mark, "amounts": amounts})
        mark = next((names[n] for n in names if n in CURRENT), None)
        if mark and any(_HISTORY.search(n) for n in names):
            of = [r for r in plan.relationships if r.source == t.name and r.target != t.name]
            if len(of) == 1:                                    # two links: which record it is the history of is not said
                out.append({"rule": "RC2", "table": t.name, "column": mark, "key": list(of[0].source_cols), "of": of[0].target})
    from . import sap_row_checks                                # GOLDSUM1: RC3 to RC5; DRAFTSUM1: RC6
    return out + sap_row_checks.candidates(plan)


def _words(c: dict, n: int, hits: int) -> str:
    if c["rule"] == "RC1":
        sums = f", and so does a sum of {', '.join(c['amounts'][:3])}" if c["amounts"] else ""
        return (f"{hits} of {n} rows in {c['table']} {'is' if hits == 1 else 'are'} marked deleted in the source ({c['column']}). A count of "
                f"rows includes {'it' if hits == 1 else 'them'}{sums}. Leave {'it' if hits == 1 else 'them'} out where the number is made")
    return (f"{hits} of {n} records in {c['table']} {'has' if hits == 1 else 'have'} more than one current row ({'+'.join(c['key'])}, "
            f"{c['column']}). A join from {c['of']} to the current row repeats {'it' if hits == 1 else 'them'}. Close the old row in the source")


def currencies(plan, measure: list, group: list[str], alias: dict[str, str]) -> list[str]:
    """The assumption a drafted SUM needs when its amount has a currency column the query does not group by; [] both
    switches off (this one, KRUSGRAPH_TRUE_TOTALS), and for a quantity. `group` holds the grouping columns as the query writes them (`t0.[WAERK]`)."""
    from . import amounts, gold_totals
    t, c = measure
    if not (on() or gold_totals.on()) or t not in plan.schema or amounts.is_quantity_like(c.rpartition("~")[2]):
        return []
    lab = amounts.label_columns(plan, t, c, "currency")
    cols = lab["columns"] + ([lab["code"]] if lab.get("code") else [])        # GOLDSUM1: a currency in a table of its own, by its code
    named = {g.split(".", 1)[1].strip("[]`\"").lower() for g in group}
    if not cols or any(x.lower() in named for _, x in cols):
        return []
    said = " and ".join(f"{a}.{b}" for a, b in ([lab["code"]] if lab.get("code") else cols))
    return [f"the sum of {t}.{c} may add several currencies: the currency of each row is in {said}. Group by it, or keep one currency"]


def check(plan, execute, tables=None) -> dict | None:
    """The `row_checks` part of validate_plan; None with the switch off or when no table has such a column."""
    if not on():
        return None
    from . import budget
    cands = [c for c in candidates(plan) if tables is None or c["table"] in tables]
    if not cands:
        return None
    from . import sap_row_checks
    d, found, left, clean = dialect_of(execute), [], [], 0
    for i, c in enumerate(cands):
        t = budget.current()
        if i >= MAX_TABLES or (t is not None and t.expired()):
            left.append(f"{c['table']} ({c['rule']}): not counted, beyond what one call counts")
            continue
        schema = plan.schema.schema
        if c["rule"] not in ("RC1", "RC2"):                     # GOLDSUM1
            sql = sap_row_checks.sql(c, schema, d)
        else:
            sql = deleted_sql(schema, c["table"], c["column"], d) if c["rule"] == "RC1" else current_sql(schema, c["table"], c["column"], c["key"], d)
        try:
            row = next(iter(execute(sql)))
            n, hits = int(row["n"] or 0), int(row["hits"] or 0)
        except Exception:                                        # noqa: BLE001 - one table that cannot be counted is said
            left.append(f"{c['table']} ({c['rule']}): the count failed")
            continue
        if hits:
            found.append({"rule": c["rule"], "table": c["table"], "column": c["column"], "rows" if c["rule"] == "RC1" else "records": n,
                          "found": hits, "what": _words(c, n, hits) if c["rule"] in ("RC1", "RC2") else sap_row_checks.words(c, n, hits)})
        else:
            clean += 1
    return {"findings": found, "clean": clean, **({"not_counted": left} if left else {}),
            "note": "Counted over the whole tables. Nothing is changed or left out for you."}
