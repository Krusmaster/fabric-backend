"""SAPPLANT1 (2 January 2027): ten row checks for the production and maintenance modules of the SAP pack, behind the same
two switches as the others (KRUSGRAPH_SAP_MODULES for the tables, KRUSGRAPH_ROW_CHECKS for the counting).

| Rule | Table | What is counted |
|---|---|---|
| RC13 | AUFK | Orders that are neither production nor process orders (AUTYP other than 10 and 40): the table holds every kind of order |
| RC14 | AFRU | Confirmations that were cancelled, and the rows that cancel them (STOKZ, STZHL): a sum over all rows counts cancelled work |
| RC15 | AFVV | Operations with confirmed scrap (XMNGA): operation quantity less yield is not what is left to make |
| RC16 | AFVV | The number of different units the operations' quantities are in (MEINH), when it is more than one |
| RC17 | AFVV | Operations without an actual finish (IEDD): a comparison of scheduled and actual finish leaves them out |
| RC18 | QMIH | Breakdowns without an end (MSAUS set, AUSBS empty): their downtime is not in any sum yet |
| RC19 | QMIH | Notifications with a malfunction start but no breakdown indicator (AUSVN, MSAUS) |
| RC20 | QMIH | The number of different units the breakdown durations are in, when it is more than one |
| RC21 | QMIH | Stops that are on more than one notification: the same equipment, start date and start time. A candidate to look at |
| RC22 | EQUZ | Pieces of equipment with more than one time segment: a join without a date repeats them |

One statement per table, counts only, never a value. RC21 and RC22 are checks of this project on the rows; no SAP page
read calls a repeated stop a fault. Each of the others counts what a trap of the module files describes, and the trap
names its page. A date is read as empty when it is NULL, blank, zeros or earlier than 2 January 1900, whatever type it
landed as. No rule joins two tables, so "confirmations added to the operation's own total" has no rule: it is a trap
and a number of the sample (sap_plant_demo.py).
"""
from __future__ import annotations

RULES = ("RC13", "RC14", "RC15", "RC16", "RC17", "RC18", "RC19", "RC20", "RC21", "RC22")
MADE = ("10", "40")                          # production and process orders (sap_pp_order_categories)
DURATIONS = (("AUSZT", "MAUEH"), ("AUSZT1", "SUNIT"))      # the two spellings the pages read print (sap_pm_downtime_view, sap_pm_notification_fields)


def candidates(by: dict, cols) -> list[dict]:
    """The tables each rule reads; `by` and `cols` as in sap_modules.candidates. Called only with the modules switch on."""
    out = []
    for (_, p), t in by.items():
        client = list((cols(t, "MANDT") or {}).values())
        if p == "AUFK" and (c := cols(t, "AUTYP")):
            out.append({"rule": "RC13", "table": t, "column": c["AUTYP"]})
        if p == "AFRU" and (c := cols(t, "STOKZ")):
            out.append({"rule": "RC14", "table": t, "column": c["STOKZ"], "other_column": (cols(t, "STZHL") or {}).get("STZHL")})
        if p == "AFVV":
            if c := cols(t, "XMNGA"):
                out.append({"rule": "RC15", "table": t, "column": c["XMNGA"]})
            if c := cols(t, "MEINH", "MGVRG"):
                out.append({"rule": "RC16", "table": t, "column": c["MEINH"], "amount": c["MGVRG"]})
            if c := cols(t, "IEDD"):
                out.append({"rule": "RC17", "table": t, "column": c["IEDD"]})
        if p == "QMIH":
            if c := cols(t, "MSAUS", "AUSBS"):
                out.append({"rule": "RC18", "table": t, "column": c["AUSBS"], "flag": c["MSAUS"]})
            if c := cols(t, "MSAUS", "AUSVN"):
                out.append({"rule": "RC19", "table": t, "column": c["MSAUS"], "other_column": c["AUSVN"]})
            for amount, unit in DURATIONS:
                if c := cols(t, amount, unit):
                    out.append({"rule": "RC20", "table": t, "column": c[unit], "amount": c[amount]})
                    break
            if c := cols(t, "EQUNR", "AUSVN", "AUZTV"):
                out.append({"rule": "RC21", "table": t, "column": c["AUSVN"], "by": [*client, c["EQUNR"], c["AUSVN"], c["AUZTV"]], "machine": c["EQUNR"]})
        if p == "EQUZ" and (c := cols(t, "EQUNR")):
            out.append({"rule": "RC22", "table": t, "column": c["EQUNR"], "by": [*client, c["EQUNR"]]})
    return out


def sql(c: dict, schema: str, d) -> str:
    q, trim = d.quote, lambda x: f"UPPER(LTRIM(RTRIM({x})))"
    a, t, rule = q(c["column"]), d.table(schema, c["table"]), c["rule"]
    empty = lambda x: f"({x} IS NULL OR {x} < '1900-01-02')"          # NULL, blank, 00000000 or a placeholder date
    unset = lambda x: f"({x} IS NULL OR {trim(x)} = '')"
    if rule in ("RC16", "RC20"):
        return (f"SELECT {d.count}(*) AS n, CASE WHEN COUNT(DISTINCT u) > 1 THEN COUNT(DISTINCT u) ELSE 0 END AS hits FROM "
                f"(SELECT {trim(a)} AS u FROM {t} WHERE {q(c['amount'])} > 0 AND {trim(a)} <> '') AS g")
    if rule in ("RC21", "RC22"):
        by = ", ".join(q(x) for x in c["by"])
        where = f" WHERE {trim(q(c['machine']))} <> '' AND NOT {empty(a)}" if rule == "RC21" else ""
        return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN c > 1 THEN 1 ELSE 0 END) AS hits FROM (SELECT {by}, {d.count}(*) AS c "
                f"FROM {t}{where} GROUP BY {by}) AS g")
    if rule == "RC13":
        hit = f"{trim(a)} NOT IN ({', '.join(repr(x) for x in MADE)})"
    elif rule == "RC14":
        hit = f"{trim(a)} = 'X'"
        if c.get("other_column"):
            hit += f" OR REPLACE({trim(q(c['other_column']))}, '0', '') <> ''"
    elif rule == "RC15":
        hit = f"{a} > 0"
    elif rule == "RC17":
        hit = empty(a)
    elif rule == "RC18":
        hit = f"{trim(q(c['flag']))} = 'X' AND {empty(a)}"
    else:
        hit = f"{unset(a)} AND NOT {empty(q(c['other_column']))}"
    return f"SELECT {d.count}(*) AS n, SUM(CASE WHEN {hit} THEN 1 ELSE 0 END) AS hits FROM {t}"


def words(c: dict, n: int, hits: int) -> str:
    one, t, col, rule = hits == 1, c["table"], c["column"], c["rule"]
    if rule == "RC13":
        return (f"{hits} of {n} orders in {t} {'is' if one else 'are'} neither a production nor a process order ({col} is not 10 or 40). The table holds "
                f"internal orders, networks, maintenance and quality orders too: keep {col} = 10 or 40 before counting what the factory makes")
    if rule == "RC14":
        return (f"{hits} of {n} confirmations in {t} {'is' if one else 'are'} cancelled or {'cancels' if one else 'cancel'} another ({col}"
                f"{', ' + c['other_column'] if c.get('other_column') else ''}). A sum of quantities or hours over all rows counts cancelled work: leave {'it' if one else 'them'} out")
    if rule == "RC15":
        return (f"{hits} of {n} operations in {t} {'has' if one else 'have'} confirmed scrap ({col}). The operation quantity less the yield is not what is left "
                f"to make there: scrap used the material and the time and will not be delivered")
    if rule == "RC16":
        return (f"The quantities of the {n} operations in {t} are in {hits} different units ({col}). A sum of {c['amount']} over them, or a comparison "
                f"with the order's quantity, adds different units: group by the unit or convert first")
    if rule == "RC17":
        return (f"{hits} of {n} operations in {t} {'has' if one else 'have'} no actual finish ({col}). A comparison of scheduled and actual finish leaves "
                f"{'it' if one else 'them'} out: {'it is' if one else 'they are'} late when the scheduled finish has passed, so count {'it' if one else 'them'} against today")
    if rule == "RC18":
        return (f"{hits} of {n} notifications in {t} {'is a breakdown' if one else 'are breakdowns'} without an end ({c['flag']} set, {col} empty). "
                f"{'Its' if one else 'Their'} downtime is in no sum yet: a total of durations is too low, and the machine may still be standing")
    if rule == "RC19":
        return (f"{hits} of {n} notifications in {t} {'has' if one else 'have'} a malfunction start ({c['other_column']}) but no breakdown indicator ({col}). "
                f"A count of breakdowns by the indicator leaves {'it' if one else 'them'} out; a count by the dates includes {'it' if one else 'them'}: say which one a number is")
    if rule == "RC20":
        return (f"The {n} breakdown durations in {t} are in {hits} different units ({col}). A sum of {c['amount']} adds them as if they were one: "
                f"convert by the unit, or work the duration out from start and end")
    if rule == "RC21":
        return (f"{hits} of {n} stops in {t} {'is' if one else 'are'} on more than one notification (the same equipment, start date and start time). "
                f"This may be one stop reported twice, which counts its downtime twice: a candidate to look at, not a finding")
    return (f"{hits} of {n} pieces of equipment in {t} {'has' if one else 'have'} more than one time segment. A join from the equipment to {t} without a date "
            f"gives one row per segment, so a stop or a cost is counted once per period: pick the segment a date falls in")
