"""The SAP business-rule findings as decisions for a person (2026-12-11, round SR5, part 1).

What the Data Dictionary (ddic.py, D3), the process flow (sap_flow.py, F3, F4, F7), SAP's texts and customizing
(sap_terms.py, D5, C1 to C4) and a declared rules file (declared_rules.py, P1 and up) found, each written as one
sentence in plain words with its number and two choices, for the review file review_plan already writes. No SQL, no
row value: a controller can read each one. Nothing is accepted on its own: every finding starts as "proposed", and the
person's choice is kept in the review file (decisions=[{"item": "<finding id>", "review": "accepted" | "rejected"}])
and carried to the next file like the decisions on keys and links.

The two choices mean the same for every finding:

    accepted  this is a rule here: the rows that do not follow it are to be looked at
    rejected  not a rule here: the rows are as they should be

Only findings with a number to decide on are listed: a rule that held for every row, a part that could not be
counted, and the flow's open items (a state of the business, not a rule) are not decisions.
"""
from __future__ import annotations

CHOICES = {"accepted": "This is a rule here: the rows that do not follow it are to be looked at.",
           "rejected": "Not a rule here: the rows are as they should be."}
PREFIX = "sap:"


def _f(rule: str, subject: str, sentence: str, number: int, source: str, contract_id: str | None = None) -> dict:
    out = {"id": f"{PREFIX}{rule}:{subject}", "rule": rule, "sentence": sentence, "number": int(number),
           "source": source, "choices": dict(CHOICES)}
    if contract_id:                                   # the data contract's rule it decides on (data_contract.draft(review=))
        out["contract_id"] = contract_id
    return out


def findings(plan, flow: dict | None = None) -> list[dict]:
    """The findings of the plan's reports (plan.ddic, plan.sap_terms, plan.declared_rules) and of `flow`
    (sap_flow.check's report, when the checks counted it), in a fixed order."""
    out: list[dict] = []
    dd = getattr(plan, "ddic", None) or {}
    for x in dd.get("links") or []:
        c = x.get("cardinality") or {}
        if c.get("holds") is False:
            counted = c.get("counted") or {}
            without = counted.get("check_rows_without", 0)
            out.append(_f("D3", f"{x['source']}.{'+'.join(x['source_cols'])}>{x['target']}",
                          f"SAP's dictionary declares {x['declared']['cardinality']} between {x['target']} and {x['source']}; "
                          f"{without} of {counted.get('check_table_rows', 0)} {x['target']} rows have no {x['source']} row.",
                          without, "SAP Data Dictionary (DD08L), counted"))
    if flow:
        f3 = next((s for s in flow.get("staircase") or [] if s["rule"] == "F3"), None)
        if f3 and f3["without"]:
            out.append(_f("F3", "posted", f"{f3['without']} of {f3['rows']} invoices have no accounting document.",
                          f3["without"], "process flow (VBRK to BKPF), counted"))
        for c in (flow.get("agreement") or {}).get("compared") or []:
            n = c["only_in_flow"] + c["only_in_reference_fields"]
            if n:
                out.append(_f("F4", c["pair"].split(" (")[0].replace(" ", "_"),
                              f"For {c['pair']}, the document flow and the reference fields disagree on {n} pair(s).",
                              n, "process flow (VBFA against the reference fields), counted"))
        for v in (flow.get("unknown_categories") or {}).get("values") or []:
            out.append(_f("F7", f"{v['column']}={v['value']}",
                          f"{v['rows']} document flow row(s) carry the category {v['value']!r}, which no list of the SAP pack knows.",
                          v["rows"], "process flow (VBFA), counted"))
    st = getattr(plan, "sap_terms", None) or {}
    for d in st.get("domains") or []:
        if d["outside_rows"]:
            vals = ", ".join(repr(x["value"]) for x in d["outside"])
            out.append(_f("D5", f"{d['table']}.{d['column']}",
                          f"{d['outside_rows']} {d['table']} row(s) hold a {d['column']} value outside its fixed values ({vals}).",
                          d["outside_rows"], f"SAP Data Dictionary ({d.get('values_from', 'DD07T')}), counted", f"d5-{d['table']}-{d['column']}"))
    for kind, c in (st.get("codes") or {}).items():
        bad = [x for e in c["clients"].values() for x in e["not_in_customizing"]]
        n = sum(x["rows"] for x in bad)
        if n:
            out.append(_f(c["rule"], f"{c['table']}.{c['column']}",
                          f"{n} {c['table']} row(s) carry {'an' if kind[0] in 'aeiou' else 'a'} {kind.replace('_', ' ')} that "
                          f"{c['customizing']} does not have "
                          f"({', '.join(sorted({x['code'] for x in bad}))}).", n, "SAP customizing, counted",
                          f"{c['rule'].lower()}-{c['table']}-{c['column']}"))
    for x in st.get("rules") or []:
        if x["do_not_follow"]:
            out.append(_f(x["id"], "rule", f"Items of a category that is not relevant for billing should have no invoice; "
                                           f"{x['do_not_follow']} of {x['items']} have one.",
                          x["do_not_follow"], "SAP customizing (TVAP), counted against the process flow", x["id"].lower()))
    o = st.get("organization")
    if o and o["differ"]:
        out.append(_f("C4", "company_code", f"{o['differ']} of {o['invoices']} invoices carry another company code than "
                                            "their sales organisation's.", o["differ"], "SAP customizing (TVKO), counted", "c4"))
    for x in (getattr(plan, "declared_rules", None) or {}).get("rules") or []:
        if x["result"] == "did not hold":
            out.append(_f(x["id"], "file", f"{x['text'] or x['form']}: did not hold for {x['did_not_hold']} of {x['rows']} "
                                           f"{x['table']} row(s).", x["did_not_hold"], "declared rules file, counted", f"p-{x['id']}"))
    return out


def lines(found: list[dict]) -> list[str]:
    """One line per finding still to decide, for the review's attention list."""
    return [f"To decide ({x['rule']}): {x['sentence']} Accept if it is a rule here, reject if the rows are right."
            for x in found if x.get("review", "proposed") in ("proposed", "open")]
