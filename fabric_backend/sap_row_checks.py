"""GOLDSUM1 (28 December 2026) and DRAFTSUM1 (the same day): four questions about SAP's accounting rows, in validate_plan's `row_checks`, behind the same
switch as the others (KRUSGRAPH_ROW_CHECKS, row_checks.py).

| Rule | Tables | What is counted |
|---|---|---|
| RC3 | VBRK and BKPF, over the plan's link | Billing documents whose accounting document names another currency (WAERK, WAERS) |
| RC4 | RBKP | Supplier references on more than one invoice of one supplier, company code, currency and gross amount. A **candidate** to look at: a supplier can use a reference again |
| RC5 | BSEG | Accounting documents whose lines do not add up to zero in company code currency (DMBTR, SHKZG) |
| RC6 | ACDOCA | Documents of one ledger whose lines do not add up to zero in company code currency (HSL per RLDNR, RBUKRS, GJAHR, BELNR) |

RC4 reads the columns SAP's own duplicate invoice check reads: supplier, currency and gross amount, and company code and
reference where they are switched on (Check for Duplicate Invoices, SAP Help Portal). SAP can compare the invoice date too; it
is not asked for here, because a second posting often has another date. A reversed invoice (RBKP.STBLG) is not counted, and a
credit memo is kept apart from an invoice (XRECH), when those columns are there. RC5 leaves out noted items (BKPF.BSTAT = S), which have one side by design. A
document can also fail to balance because a line is missing from the extract, and the finding says so.

RC6 is asked per ledger, because each ledger holds the document itself. SAP keeps a zero balance per document in the
Universal Journal (LEDGER below); that HSL carries its own sign is read from the SAP pack, not from an SAP page. A row
without a document number is not a document and is left out.

One statement per table, counts only, never a value. By the SAP pack's names, so only where the pack knows the tables."""
from __future__ import annotations

SOURCE = "https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/af9ef57f504840d2b81be8667206d485/a971b6531de6b64ce10000000a174cb4.html"
LEDGER = "https://help.sap.com/docs/SAP_S4HANA_ON-PREMISE/8fbeed5f2046489696a50ac7fd76f9c6/0d51d7531a4d424de10000000a174cb4.html"


def candidates(plan) -> list[dict]:
    known = (getattr(plan, "pack", None) or {}).get("tables") or {}
    from .prefixed_names import plain                              # LEFT1: BSEG~DMBTR in BSEG is DMBTR
    by: dict[tuple[str, str], str] = {}
    for t, p in known.items():
        if t in plan.schema:
            by.setdefault((t.rpartition(".")[0], p), t)
    out = []

    def cols(table: str, *names: str) -> dict | None:
        have = {plain(table, c).upper(): c for c in plan.schema[table].column_names}
        return {n: have[n] for n in names} if all(n in have for n in names) else None

    def link(a: str, b: str):
        return next((r for r in plan.relationships if r.source == a and r.target == b), None)
    for (place, p), t in by.items():
        if p == "VBRK" and (b := by.get((place, "BKPF"))) and (r := link(t, b)) and (v := cols(t, "WAERK")) and (w := cols(b, "WAERS")):
            out.append({"rule": "RC3", "table": t, "column": v["WAERK"], "other": b, "other_column": w["WAERS"], "on": list(zip(r.source_cols, r.target_cols))})
        elif p == "RBKP" and (c := cols(t, "BUKRS", "LIFNR", "XBLNR", "WAERS", "RMWWR")):
            more = [x[0] for n in ("MANDT", "XRECH") if (x := list((cols(t, n) or {}).values()))]
            back = cols(t, "STBLG")
            out.append({"rule": "RC4", "table": t, "column": c["XBLNR"], "by": [*more, *c.values()], "reversed": back["STBLG"] if back else None})
        elif p == "BSEG" and (c := cols(t, "BUKRS", "BELNR", "GJAHR", "DMBTR", "SHKZG")):
            key = [*(cols(t, "MANDT") or {}).values(), c["BUKRS"], c["BELNR"], c["GJAHR"]]
            b = by.get((place, "BKPF"))
            r, state = (link(t, b), cols(b, "BSTAT")) if b else (None, None)
            out.append({"rule": "RC5", "table": t, "column": c["DMBTR"], "side": c["SHKZG"], "key": key,
                        **({"head": b, "on": list(zip(r.source_cols, r.target_cols)), "state": state["BSTAT"]} if r and state else {})})
        elif p == "ACDOCA" and (c := cols(t, "RLDNR", "RBUKRS", "GJAHR", "BELNR", "HSL")):
            key = [*(cols(t, "RCLNT") or {}).values(), c["RLDNR"], c["RBUKRS"], c["GJAHR"], c["BELNR"]]
            out.append({"rule": "RC6", "table": t, "column": c["HSL"], "key": key, "number": c["BELNR"]})
    from . import sap_modules                                      # SAPMOD1: RC7 to RC12, only with KRUSGRAPH_SAP_MODULES
    return out + sap_modules.candidates(by, cols)


def sql(c: dict, schema: str, d) -> str:
    q, trim = d.quote, lambda x: f"LTRIM(RTRIM({x}))"
    from . import sap_modules_more                                 # SAPMORE1: RC23 to RC32, only with KRUSGRAPH_SAP_MODULES
    if c["rule"] in sap_modules_more.RULES:
        return sap_modules_more.sql(c, schema, d)
    from . import sap_modules_more2                                # SAPMORE2: RC33 to RC41, under the same switch
    if c["rule"] in sap_modules_more2.RULES:
        return sap_modules_more2.sql(c, schema, d)
    from . import sap_modules
    if c["rule"] in sap_modules.RULES:
        return sap_modules.sql(c, schema, d)
    if c["rule"] == "RC3":
        a, b = f"v.{q(c['column'])}", f"b.{q(c['other_column'])}"
        on = " AND ".join(f"v.{q(x)} = b.{q(y)}" for x, y in c["on"])
        return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN {trim(a)} <> {trim(b)} THEN 1 ELSE 0 END) AS hits FROM {d.table(schema, c['table'])} AS v "
                f"INNER JOIN {d.table(schema, c['other'])} AS b ON {on} WHERE {trim(a)} <> '' AND {trim(b)} <> ''")
    if c["rule"] == "RC4":
        by = ", ".join(q(x) for x in c["by"])
        live = f" AND ({q(c['reversed'])} IS NULL OR {trim(q(c['reversed']))} = '')" if c["reversed"] else ""
        return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN c > 1 THEN 1 ELSE 0 END) AS hits FROM (SELECT {by}, {d.count}(*) AS c "
                f"FROM {d.table(schema, c['table'])} WHERE {trim(q(c['column']))} <> ''{live} GROUP BY {by}) AS g")
    by = ", ".join(f"s.{q(x)}" for x in c["key"])
    if c["rule"] == "RC6":
        return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN ABS(total) >= 0.005 THEN 1 ELSE 0 END) AS hits FROM (SELECT {by}, "
                f"SUM(s.{q(c['column'])}) AS total FROM {d.table(schema, c['table'])} AS s WHERE {trim('s.' + q(c['number']))} <> '' GROUP BY {by}) AS g")
    noted = ""
    if c.get("head"):
        on = " AND ".join(f"b.{q(y)} = s.{q(x)}" for x, y in c["on"])
        noted = f" WHERE NOT EXISTS (SELECT 1 FROM {d.table(schema, c['head'])} AS b WHERE {on} AND {trim('b.' + q(c['state']))} = 'S')"
    amount = f"s.{q(c['column'])}"
    return (f"SELECT {d.count}(*) AS n, SUM(CASE WHEN ABS(total) >= 0.005 THEN 1 ELSE 0 END) AS hits FROM (SELECT {by}, "
            f"SUM(CASE WHEN s.{q(c['side'])} = 'H' THEN -{amount} ELSE {amount} END) AS total FROM {d.table(schema, c['table'])} AS s{noted} GROUP BY {by}) AS g")


def words(c: dict, n: int, hits: int) -> str:
    one = hits == 1
    from . import sap_modules_more
    if c["rule"] in sap_modules_more.RULES:
        return sap_modules_more.words(c, n, hits)
    from . import sap_modules_more2
    if c["rule"] in sap_modules_more2.RULES:
        return sap_modules_more2.words(c, n, hits)
    from . import sap_modules
    if c["rule"] in sap_modules.RULES:
        return sap_modules.words(c, n, hits)
    if c["rule"] == "RC3":
        return (f"{hits} of {n} billing documents in {c['table']} {'has' if one else 'have'} an accounting document in another currency "
                f"({c['table']}.{c['column']}, {c['other']}.{c['other_column']}). One of the two is wrong, or the posting was translated: look at {'it' if one else 'them'}")
    if c["rule"] == "RC4":
        return (f"{hits} of {n} supplier references in {c['table']} {'is' if one else 'are'} on more than one invoice of the same supplier, company code, "
                f"currency and gross amount ({c['column']}). This may be an invoice posted twice, or a supplier that used the reference again: "
                f"a candidate to look at, not a finding")
    if c["rule"] == "RC6":
        return (f"{hits} of {n} documents in {c['table']} {'does' if one else 'do'} not add up to zero in {'its' if one else 'their'} ledger in company "
                f"code currency ({c['column']}, read as a signed amount). A line is missing from the extract, or the document itself is wrong")
    return (f"{hits} of {n} documents in {c['table']} {'does' if one else 'do'} not add up to zero in company code currency ({c['column']} by {c['side']}). "
            "A line is missing from the extract, or the document itself is wrong")
