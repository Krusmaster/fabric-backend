"""VALUE2 (2 January 2027): "Did we pay an invoice twice?", a notebook draft behind KRUSGRAPH_INVOICE_PAIRS.

Off by default; off, every answer is byte for byte as before. On:

    plan_part(plan)                      analysis_plan adds `invoice_pairs`: which tables carry the question and what is missing
    draft(plan, info, output_schema)     analysis_notebook_draft with analysis "INVOICE_PAIRS" answers with the notebook

It builds on validate_plan's row check RC4 (sap_row_checks.py), which counts supplier references on more than one
invoice of one supplier, company code, currency and gross amount in RBKP. That count is this notebook's "simple list".
The notebook goes on from there: it shows the pairs with the reason for each, finds the pairs RC4's exact match cannot
(a reference written in another way, another supplier number, another company code, no reference), says whether the
two invoices are cleared, and sets aside what is not a pair to act on (instalments, recurring invoices, a pair one of
which a credit memo or a reversal took back). It gives pairs to look at and never a verdict.

It reads the supplier line items BSIK (open) and BSAK (cleared) when they are there, and RBKP otherwise. It reads no
name, no bank detail and no text field, and it never prints or writes a reference: a reference is free text and can
hold a person's name or an account number. References are only compared.

The field names are as SAP Help Portal lists them on the pages named in the docs page's Sources (read 2 January 2027):
BSIK and BSAK BUKRS, BELNR, GJAHR, BUZEI, LIFNR, UMSKZ, BLART, BLDAT, XBLNR, REBZG, ZLSPR, WAERS, WRBTR, SHKZG, AUGBL;
RBKP BUKRS, BELNR, GJAHR, LIFNR, XBLNR, BLDAT, WAERS, RMWWR, XRECH, STBLG, ZLSPR.
"""
from __future__ import annotations

from pathlib import Path

from . import counting_notebooks as N

SWITCH = "KRUSGRAPH_INVOICE_PAIRS"
KEY = "invoice_pairs"
ANALYSIS = "INVOICE_PAIRS"
NAMES = (ANALYSIS,)
QUESTION = "Did we pay an invoice twice?"
OUTPUT = ("invoice_pairs", "invoice_pairs_recurring")
MONDAY = ("On Monday: open the pairs where both invoices are cleared, put the two invoices side by side, and write beside each pair: "
          "the same invoice, or two invoices.")
CORE = Path(__file__).with_name("invoice_pairs_core.py").read_text(encoding="utf-8")
ITEM = ("BUKRS", "BELNR", "GJAHR", "BUZEI", "LIFNR", "UMSKZ", "BLART", "BLDAT", "XBLNR", "REBZG", "ZLSPR", "WAERS", "WRBTR", "SHKZG", "AUGBL")
FIELDS = {"open": ITEM, "cleared": ITEM,
          "invoices": ("BUKRS", "BELNR", "GJAHR", "LIFNR", "XBLNR", "BLDAT", "WAERS", "RMWWR", "XRECH", "STBLG", "ZLSPR")}
NEEDED = {"open": ("BUKRS", "BELNR", "GJAHR", "LIFNR", "XBLNR", "BLDAT", "WAERS", "WRBTR", "SHKZG"),
          "cleared": ("BUKRS", "BELNR", "GJAHR", "LIFNR", "XBLNR", "BLDAT", "WAERS", "WRBTR", "SHKZG"),
          "invoices": ("BUKRS", "BELNR", "GJAHR", "LIFNR", "XBLNR", "WAERS", "RMWWR")}
WANTED = ("BSIK", "BSAK", "RBKP")


def enabled(environ=None) -> bool:
    return N.on(SWITCH, environ)


def find(plan) -> dict | None:
    by = N.sap_tables(plan, WANTED)
    if not any(by.values()):
        return None
    items = bool(by["BSIK"] or by["BSAK"])
    tables = {"open": by["BSIK"], "cleared": by["BSAK"], "invoices": None} if items else {"open": None, "cleared": None, "invoices": by["RBKP"]}
    cols = {role: N.columns(plan, tables[role], FIELDS[role]) for role in tables}
    missing = []
    if items:
        missing += [f"{t} ({what})" for t, what in (("BSIK", "the open supplier items"), ("BSAK", "the cleared supplier items")) if not by[t]]
    for role in tables:
        if tables[role]:
            missing += [f"{tables[role]}: a column for {f}" for f in NEEDED[role] if not cols[role].get(f)]
    said = []
    if not items:
        said.append(f"{by['RBKP']} does not say whether an invoice is cleared: every pair has the status 'not known'. With BSIK and BSAK "
                    "in the schema the notebook reads those instead")
        for f, why in (("STBLG", "a reversed invoice cannot be left out"), ("XRECH", "a credit memo cannot be told from an invoice"),
                       ("BLDAT", "no pair can be found by the invoice date")):
            if not cols["invoices"].get(f):
                said.append(f"{f} is not in {by['RBKP']}: {why}")
    else:
        said.append("Which document types are credit memos and reversals differs between systems: the notebook prints the document "
                    "types it finds, and you name them in the first cell (TAKEN_BACK_TYPES)")
        for role in ("open", "cleared"):
            for f, why in (("REBZG", "a credit memo that names its invoice cannot be matched"), ("AUGBL", "an invoice cleared against a credit "
                           "memo cannot be told from a paid one"), ("UMSKZ", "down payments cannot be left out")):
                if tables[role] and not cols[role].get(f):
                    said.append(f"{f} is not in {tables[role]}: {why}")
    return {"tables": tables, "columns": cols, "missing": missing, "caveats": said}


def plan_part(plan) -> dict:
    """What analysis_plan adds under `invoice_pairs` (only with the switch on): names only, nothing counted."""
    f = find(plan)
    if f is None:
        return N.missing_part(QUESTION, "SAP's supplier line items BSIK (open) and BSAK (cleared), or RBKP (the invoices entered in purchasing)",
                              "Land the tables, then ask analysis_plan again.")
    ready = not f["missing"]
    return {"question": QUESTION, "readiness": "ready" if ready else "missing", "uses": {k: v for k, v in f["tables"].items() if v},
            "missing": f["missing"], "caveats": f["caveats"], "rule": N.RULE_WORDS, "on_monday": MONDAY,
            "builds_on": "validate_plan's row check RC4 counts the exact matches in RBKP; this notebook shows the pairs, with the reason for each",
            "next_step": (f"analysis_notebook_draft with analysis {ANALYSIS}: a notebook you run in Fabric; it writes "
                          + " and ".join(OUTPUT) + " in a schema of its own" if ready else "Land what is missing, then ask again.")}


# ------------------------------------------------------------------ the notebook's cells ------------------------------
def _intro(s: dict) -> str:
    f = s["found"]
    lines = [f"# {QUESTION}", "", "Drafted by Krusgraph for SAP's supplier invoices in "
             + ", ".join(f"`{t}`" for t in f["tables"].values() if t) + f" in `{s['source']['schema']}`.", "",
             "**What it does.** It gives pairs of supplier invoices that look alike, with the reason for each pair and whether the "
             "two are cleared. The reasons: the same reference; the same reference in another company code; a reference that "
             "differs only in how it is written; the same amount and invoice date with another reference; the same reference, "
             "amount and date under another supplier number.", "",
             "**Beside it, the simple list.** Invoices of one supplier and company code with the same reference, currency and "
             "amount: the exact match. The notebook says when the two lists hold the same pairs.", "",
             "**What it does not do.** It gives no verdict. A pair is a question: two invoices can be alike and both be right. "
             "It does not say that anything was paid twice, and it does not judge anyone. It reads no name, no bank detail "
             "and no text, and it never shows a reference: a reference is free text. You look at the two invoices and decide.", ""]
    if f["caveats"]:
        lines += ["**Seen in the tables when this was drafted.**", *[f"- {c}" for c in f["caveats"]], ""]
    lines += ["Krusgraph wrote this notebook and ran nothing: you run it. It reads the tables named in the first cell and writes "
              + " and ".join(f"`{s['output_schema']}.{o}`" for o in OUTPUT) + "."]
    return "\n".join(lines)


def _params(s: dict) -> str:
    return "\n".join([
        N.head(s),
        'INVOICE_SIDE = "H"               # the value of SHKZG on an invoice line (a credit on the supplier account); the notebook',
        "#                                  prints the lines per side and document type, so you can see that this is right",
        "TAKEN_BACK_TYPES = []            # document types (BLART) that are credit memos or reversals in your system, e.g. ['K2']",
        "COMPANY_CODES = None             # e.g. ['1000']: only these company codes (BUKRS); None: all",
        "FROM_DATE = None                 # 'YYYY-MM-DD': only invoices dated from that day; None: all",
        N.tail(s)])


READ = '''# Read: each table once, and only the columns named in the first cell. No name, no bank detail and no text is read.
''' + N.HELPERS + '''


roles = [r for r in ("open", "cleared", "invoices") if P["tables"].get(r)]
if not roles:
    raise ValueError("No table is named. Name BSIK and BSAK, or RBKP, in P['tables'], or nothing can be compared.")
for role in roles:
    for needed in NEEDED[role]:
        if not P["columns"][role].get(needed):
            raise ValueError(f"{P['tables'][role]} has no column for {needed}. Name it in P['columns']['{role}'].")
if "invoices" in roles:
    rows = read("invoices")
    keys = [(text(r.get("client")), text(r.get("BELNR")), text(r.get("GJAHR"))) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{P['tables']['invoices']}: an invoice number and year is there more than once. Every such invoice would be a "
                         "pair with itself. Nothing was compared. Check the client column and that the table is one copy.")
    docs, read_notes = sap_invoices(rows)
else:
    open_rows, cleared_rows = read("open"), read("cleared")
    keys = [(text(r.get("client")), text(r.get("BUKRS")), text(r.get("BELNR")), text(r.get("GJAHR")), text(r.get("BUZEI")))
            for r in open_rows + cleared_rows]
    if P["columns"]["open"].get("BUZEI") and P["columns"]["cleared"].get("BUZEI") and len(keys) != len(set(keys)):
        raise ValueError("A line (company code, document, year, line) is there more than once, in one table or in both. Every such "
                         "invoice would be counted twice. Nothing was compared. Check the client column and that each table is one copy.")
    docs, read_notes = sap_items(open_rows, cleared_rows, invoice_side=INVOICE_SIDE, taken_back_types=tuple(TAKEN_BACK_TYPES))
    print("Lines per side (SHKZG) and document type (BLART):")
    for side, types in read_notes["sides"].items():
        print("  ", side, "invoice side" if side == INVOICE_SIDE else "other side", types)
    if not TAKEN_BACK_TYPES:
        print("No document type is named as a credit memo or a reversal (TAKEN_BACK_TYPES). A pair where one invoice was taken back is "
              "then only set apart when the other line names the invoice.")
if COMPANY_CODES:
    docs = [d for d in docs if d["company"] in COMPANY_CODES]
if FROM_DATE:
    docs = [d for d in docs if d["date"] is None or d["date"] >= as_date(FROM_DATE)]
print(len(docs), "documents read")'''

RUN = '''# Compare, and say what was found. Every sentence below is printed by the code above. No reference is printed.
import datetime as _dt

today = as_date(AS_OF) or _dt.date.today()
R = report(docs, today)
R["notes"].update({k: v for k, v in read_notes.items() if k != "sides"})
for sentence in said(R):
    print("-", sentence)


def line(p):
    a, b = p["first"], p["second"]
    return {"reason": p["reason"], "status": p["status"], "amount": p["amount"], "currency": p["currency"], "days_apart": p["days_apart"],
            "payment_block": "yes" if p["blocked"] else "", "supplier_1": a["supplier"], "document_1": "/".join((a["company"], a["number"], a["year"])),
            "date_1": a["date"], "supplier_2": b["supplier"], "document_2": "/".join((b["company"], b["number"], b["year"])), "date_2": b["date"]}


COLUMNS = ["reason", "status", "amount", "currency", "days_apart", "payment_block", "supplier_1", "document_1", "date_1", "supplier_2",
           "document_2", "date_2"]
print()
print("Pairs to look at, both cleared first, then the highest amount. The rule:", RULE)
show([line(p) for p in R["pairs"][:200]], COLUMNS)
print("Beside it, the simple list:", SIMPLE, "It holds", R["simple_pairs"], "pairs in", R["simple_groups"], "groups.")
if R["credited"]:
    print("Set apart: one of the two was taken back by a credit memo or a reversal.")
    show([line(p) for p in R["credited"][:200]], COLUMNS)
if R["recurring"]:
    print("Recurring invoices, one line each:")
    show(R["recurring"], ["supplier", "company", "amount", "currency", "invoices", "first", "last", "cleared"])'''

WRITE_ROWS = '''

pair_rows = [(str(today), p["reason"], p["status"], bool(p["credited"]), bool(p["simple"]), _f(p["amount"]), p["currency"],
              None if p["days_apart"] is None else int(p["days_apart"]), bool(p["blocked"]),
              p["first"]["company"], p["first"]["number"], p["first"]["year"], p["first"]["supplier"], _s(p["first"]["date"]),
              p["second"]["company"], p["second"]["number"], p["second"]["year"], p["second"]["supplier"], _s(p["second"]["date"]))
             for p in R["pairs"] + R["credited"]]
recurring_rows = [(str(today), g["supplier"], g["company"], _f(g["amount"]), g["currency"], int(g["invoices"]), _s(g["first"]), _s(g["last"]),
                   int(g["cleared"])) for g in R["recurring"]]
if not WRITE_OUTPUT:
    print("WRITE_OUTPUT = False: nothing was written")
else:
    write({pairs}, pair_rows,
          "as_of string, reason string, status string, taken_back boolean, on_simple_list boolean, amount double, currency string, "
          "days_apart int, payment_block boolean, company_code_1 string, document_1 string, year_1 string, supplier_1 string, "
          "invoice_date_1 string, company_code_2 string, document_2 string, year_2 string, supplier_2 string, invoice_date_2 string")
    write({recurring}, recurring_rows,
          "as_of string, supplier string, company_code string, amount double, currency string, invoices int, first_date string, "
          "last_date string, cleared int")'''

MEASURE = '''# Measure it yourself, before and after. Note these numbers today. In three months run the notebook again and compare.
print(f"Pairs to look at today: {len(R['pairs'])}, of which both invoices are cleared: {len(R['first'])}.")
print("""The notebook cannot know how many of them are one invoice entered twice. Only a person who opens the two can. Write
beside each pair what it was. In three months, run the notebook again with FROM_DATE set to today: the pairs that
have come since. Other things change that number too: more invoices, a new supplier, a changed way of writing
references, and whether the system's own check for duplicate invoices is switched on for a supplier. So fewer pairs
is not proof that the looking caused it. The number that means something is the one you wrote down yourself: of the
pairs looked at, how many were the same invoice.""")
print(MONDAY)'''


def spec(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    return N.spec(find(plan), info, output_schema, ANALYSIS, QUESTION, "SAP's supplier line items BSIK and BSAK, or RBKP")


def cells(s: dict) -> list[tuple[str, str]]:
    write = N.write_cell(s, WRITE_ROWS, pairs=OUTPUT[0], recurring=OUTPUT[1])
    return [("markdown", _intro(s)), ("parameters", _params(s)), ("code", CORE), ("code", f"NEEDED = {NEEDED!r}\n" + READ), ("code", RUN),
            ("code", write), ("code", f"MONDAY = {N.py(MONDAY)}\n" + MEASURE)]


def notebook_source(s: dict) -> str:
    return N.source_text(s, cells(s))


STEPS = ("read each table once, and only the columns named: no name, no bank detail and no text",
         "the lines of one document are one invoice, so instalments are never a pair; payments and down payments are left out",
         "invoices of the same amount and currency are compared two by two; a pair needs one of five reasons",
         "recurring invoices are one line; a pair one of which a credit memo or a reversal took back is set apart",
         "each pair says whether both, one or none of the two is cleared; no reference is printed or written",
         "the simple list beside it (the exact match that row check RC4 counts), and numbers to note today")


def draft(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    s = spec(plan, info, output_schema)
    return N.answer(s, cells(s), OUTPUT, STEPS, MONDAY)
