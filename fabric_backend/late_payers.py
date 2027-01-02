"""DSO1 (1 January 2027): "Who pays late, and who do we call first?", a notebook draft behind KRUSGRAPH_LATE_PAYERS.

Off by default; off, every answer is byte for byte as before (analysis A2 is refused as "planned", analysis_plan has
no `late_payers` part). On:

    plan_part(plan)                      analysis_plan adds `late_payers`: which tables carry the question, in which
                                         of two shapes, and what is missing
    draft(plan, info, output_schema)     analysis_notebook_draft with analysis "A2" answers with the notebook

Two shapes, found by fixed rules over the plan (never AI):

    sap        SAP's customer ledger as the SAP pack knows it: BSID (open items) and BSAD (cleared items), with KNB1
               (the customer's terms per company code), BKPF (which documents were reversed) and KNA1 (only to see
               whether two numbers carry the same name) when they are in the schema
    invoices   a general invoice table and a payments table outside SAP, found by their column names, with a customer
               table when there is one; every role is named in the notebook's first cell and can be changed there

What the notebook does is in late_payers_core.py: plain Python without a model, held in the notebook as one cell, so the
notebook a person runs is the code the tests ran. The Spark cells only read the columns and hand the rows over. The
notebook creates two tables in a schema of its own when the person runs it; Krusgraph runs nothing and reads no result.
A customer's name is never read: two numbers with the same name are found on a one-way hash made inside Spark.

SAP's field names (ZFBDT, ZBD1T to ZBD3T, NETDT, AUGDT, SHKZG, REBZG, ZLSPR, MANSP, ZTERM, UMSKZ; KNB1.ZTERM; BKPF.STBLG)
are as SAP Help Portal lists them on the pages named in the docs page's Sources (read 1 January 2027). Which of the
three day fields gives the net due date is this notebook's own stated rule (the last one that is filled); where the
table has SAP's own net due date (NETDT) that is used instead.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import notebook as _nb
from .infer import PlanInputError

SWITCH = "KRUSGRAPH_LATE_PAYERS"
_ON = {"1", "true", "yes", "on"}
ANALYSIS = "A2"
NAMES = (ANALYSIS, "LATE_PAYERS")
MARK = "krusgraph.analysis"
OUTPUT = ("late_payers_customers", "late_payers_open_invoices")
MAX_LINES = 2_000_000
QUESTION = "Who pays late, and who do we call first?"
CORE = Path(__file__).with_name("late_payers_core.py").read_text(encoding="utf-8")

# SAP's customer line item fields the notebook reads when the table has them; the first five must be there.
SAP_NEEDED = ("KUNNR", "BELNR", "SHKZG", "WRBTR", "AUGDT")
SAP_FIELDS = (*SAP_NEEDED, "BUKRS", "GJAHR", "BLDAT", "BUDAT", "BLART", "WAERS", "ZFBDT", "ZBD1T", "ZBD2T", "ZBD3T", "NETDT",
              "UMSKZ", "REBZG", "ZLSPR", "MANSP", "ZTERM")
CLIENT = ("MANDT", "RCLNT", "CLIENT")

# A general invoice table: the words a column name is read by, in order. A role no column fits stays None.
INVOICE_ROLES = {
    "invoice": ("invoice_id", "invoice_number", "invoice_no", "invoiceno", "invoicenumber", "invoice", "document_number", "fakturanummer",
                "faktura_id", "fakturanr", "rechnungsnummer", "id"),
    "customer": ("customer_id", "customer_number", "customer_no", "customer", "kundnummer", "kund_id", "kundnr", "kunde", "debitor"),
    "invoice_date": ("invoice_date", "document_date", "posting_date", "fakturadatum", "rechnungsdatum", "issued", "date"),
    "due_date": ("due_date", "duedate", "due", "forfallodatum", "förfallodatum", "faelligkeit", "faelligkeitsdatum"),
    "terms_days": ("terms_days", "payment_terms_days", "net_days", "payment_days", "betalningsvillkor_dagar", "zahlungsziel"),
    "amount": ("amount", "total", "invoice_amount", "gross_amount", "belopp", "betrag"),
    "currency": ("currency", "currency_code", "valuta", "waehrung"),
    "cancelled": ("cancelled", "canceled", "is_cancelled", "void", "voided", "makulerad", "storniert"),
    "credit_for": ("credit_for", "credits_invoice", "credited_invoice", "original_invoice", "krediterar"),
    "disputed": ("disputed", "dispute", "in_dispute", "on_hold", "blocked", "tvist", "bestridd"),
    "order_terms_days": ("order_terms_days", "agreed_terms_days", "contract_terms_days"),
}
PAYMENT_ROLES = {
    "invoice": ("invoice_id", "invoice_number", "invoice_no", "invoice", "fakturanummer", "faktura_id", "rechnungsnummer"),
    "customer": INVOICE_ROLES["customer"],
    "paid_date": ("paid_date", "payment_date", "paid", "betaldatum", "zahlungsdatum", "value_date", "date"),
    "amount": ("amount", "paid_amount", "payment_amount", "belopp", "betrag"),
    "currency": INVOICE_ROLES["currency"],
}
CUSTOMER_ROLES = {
    "customer": INVOICE_ROLES["customer"] + ("id",),
    "terms_days": INVOICE_ROLES["terms_days"] + ("terms",),
    "same_company": ("name", "customer_name", "company_name", "namn", "vat_number", "vat", "org_number", "orgnr", "organisationsnummer"),
}
INVOICE_TABLES = ("invoice", "invoices", "faktura", "fakturor", "rechnung", "rechnungen", "ar_invoices", "sales_invoices", "customer_invoices")
PAYMENT_TABLES = ("payment", "payments", "betalning", "betalningar", "zahlung", "zahlungen", "receipts", "customer_payments", "ar_payments")
CUSTOMER_TABLES = ("customer", "customers", "kund", "kunder", "kunde", "kunden", "debitor")


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


def asks_for(analysis: str) -> bool:
    """True when the switch is on and `analysis` names this notebook (A2, or late_payers)."""
    return enabled() and str(analysis).strip().upper() in NAMES


def _norm(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def _py(v) -> str:
    return json.dumps(v, ensure_ascii=False)


# ------------------------------------------------------------------ which tables, in which shape -----------------------

def _role(table, words) -> str | None:
    have = {_norm(c.name): c.name for c in table.columns}
    for w in words:
        if _norm(w) in have:
            return have[_norm(w)]
    return None


def _table(plan, names):
    want = [_norm(n) for n in names]
    found = sorted((t for t in plan.schema if _norm(t.name) in want), key=lambda t: want.index(_norm(t.name)))
    return found[0] if found else None


def _sap(plan) -> dict | None:
    from . import analysis_plan as _ap
    names = _ap._pack_names(plan)
    by = {}
    for table in sorted(names):
        by.setdefault(_ap._norm(names[table]), table)
    ledgers = {k: by.get(k) for k in ("BSID", "BSAD")}
    if not any(ledgers.values()):
        return None
    tables = {"open": ledgers["BSID"], "cleared": ledgers["BSAD"], "customer_terms": by.get("KNB1"), "documents": by.get("BKPF"),
              "customer_names": by.get("KNA1")}
    first = ledgers["BSID"] or ledgers["BSAD"]
    cols = {f: _ap._column(plan, first, [f]) for f in SAP_FIELDS}
    for other in (t for t in ledgers.values() if t and t != first):       # a field both ledgers must have under one name
        cols = {f: c if c and _ap._column(plan, other, [f]) == c else None for f, c in cols.items()}
    client = next((c for c in (_ap._column(plan, first, [x]) for x in CLIENT) if c), None)
    side = {"customer_terms": ("KUNNR", "BUKRS", "ZTERM"), "documents": ("BUKRS", "BELNR", "GJAHR", "STBLG"), "customer_names": ("KUNNR", "NAME1")}
    joins = {}
    for role, fields in side.items():
        t = tables[role]
        got = {f: _ap._column(plan, t, [f]) for f in fields} if t else {}
        got["client"] = next((c for c in (_ap._column(plan, t, [x]) for x in CLIENT) if c), None) if t else None
        if t and all(got[f] for f in fields):
            joins[role] = got
        else:
            tables[role] = None
    missing = [f for f in SAP_NEEDED if not cols[f]]
    if not (cols["NETDT"] or cols["ZFBDT"]):
        missing.append("ZFBDT (or NETDT)")
    said = []
    if not tables["open"]:
        said.append("BSID (open items) is not in the schema: nothing is open, so there is no call list, only how customers paid")
    if not tables["cleared"]:
        said.append("BSAD (cleared items) is not in the schema: nothing is known about how customers usually pay")
    if not tables["customer_terms"]:
        said.append("KNB1 is not in the schema: an invoice's terms cannot be compared with the customer's")
    if not tables["documents"]:
        said.append("BKPF is not in the schema: a reversed invoice cannot be told from one that was paid on the day it was reversed")
    for f, why in (("REBZG", "a part payment cannot be taken off its invoice"), ("ZLSPR", "a payment block is not seen"),
                   ("WAERS", "all amounts are read as one currency"), ("UMSKZ", "down payments and other special items are not told apart")):
        if not cols[f]:
            said.append(f"{f} is not in the ledger table: {why}")
    return {"shape": "sap", "tables": tables, "columns": cols, "client": client, "joins": joins, "missing": missing, "caveats": said}


def _invoices(plan) -> dict | None:
    inv = _table(plan, INVOICE_TABLES)
    if inv is None:                                                       # no table by that name: one with a due date, a customer and an amount
        fits = [t for t in plan.schema if all(_role(t, INVOICE_ROLES[r]) for r in ("due_date", "customer", "amount"))]
        inv = fits[0] if len(fits) == 1 else None
    if inv is None:
        return None
    pay, cust = _table(plan, PAYMENT_TABLES), _table(plan, CUSTOMER_TABLES)
    roles = {"invoices": {"table": inv.name, **{r: _role(inv, w) for r, w in INVOICE_ROLES.items()}},
             "payments": ({"table": pay.name, **{r: _role(pay, w) for r, w in PAYMENT_ROLES.items()}} if pay else None),
             "customers": ({"table": cust.name, "customer": _role(cust, CUSTOMER_ROLES["customer"]),
                            "terms_days": _role(cust, CUSTOMER_ROLES["terms_days"]),
                            "same_company": [c.name for c in cust.columns if _norm(c.name) in [_norm(w) for w in CUSTOMER_ROLES["same_company"]]]}
                           if cust else None)}
    missing = [f"{inv.name}: a column for {r.replace('_', ' ')}" for r in ("invoice", "customer", "invoice_date", "amount")
               if not roles["invoices"][r]]
    if not (roles["invoices"]["due_date"] or roles["invoices"]["terms_days"]):
        missing.append(f"{inv.name}: a due date or the terms in days")
    if not pay:
        missing.append("a payments table (payments, betalningar, receipts ...)")
    else:
        missing += [f"{pay.name}: a column for {r.replace('_', ' ')}" for r in ("paid_date", "amount") if not roles["payments"][r]]
    said = []
    if pay and not roles["payments"]["invoice"]:
        said.append(f"{pay.name} has no column that names the invoice: no payment can be taken off an invoice, so every invoice stays open")
    if not roles["invoices"]["currency"]:
        said.append(f"{inv.name} has no currency column: all amounts are read as one currency")
    if not cust or not roles["customers"]["terms_days"]:
        said.append("no customer table with terms in days: an invoice's terms cannot be compared with the customer's")
    return {"shape": "invoices", "roles": roles, "missing": missing, "caveats": said}


def find(plan) -> dict | None:
    """The shape the schema carries: SAP's ledger when the pack knows a table of it, else a general invoice table."""
    return _sap(plan) or _invoices(plan)


def plan_part(plan) -> dict:
    """What analysis_plan adds under `late_payers` (only with the switch on): names only, nothing counted."""
    f = find(plan)
    if f is None:
        return {"question": QUESTION, "readiness": "missing", "shape": None,
                "missing": ["SAP's customer ledger (BSID open items, BSAD cleared items), or an invoice table with a customer, a date, "
                            "an amount and a due date or terms, and a payments table"],
                "next_step": "Land the invoices and the payments, then ask analysis_plan again."}
    uses = ({k: v for k, v in f["tables"].items() if v} if f["shape"] == "sap" else
            {k: v["table"] for k, v in f["roles"].items() if v})
    ready = not f["missing"]
    return {"question": QUESTION, "readiness": "ready" if ready else "missing", "shape": f["shape"], "uses": uses,
            "missing": f["missing"], "caveats": f["caveats"], "rule": RULE_WORDS,
            "next_step": (f"analysis_notebook_draft with analysis {ANALYSIS}: a notebook you run in Fabric; it writes "
                          f"{OUTPUT[0]} and {OUTPUT[1]} in a schema of its own" if ready else "Land what is missing, then ask again.")}


RULE_WORDS = ("Fixed rules over table and column names, no AI. The notebook counts; it shows what goes together, not why, "
              "and the person decides who to call.")


# ------------------------------------------------------------------ the notebook's cells ------------------------------

def _intro(s: dict) -> str:
    where = ("SAP's customer ledger: " + ", ".join(f"`{t}`" for t in s["found"]["tables"].values() if t) if s["shape"] == "sap" else
             "the invoice table " + " and ".join(f"`{v['table']}`" for v in s["found"]["roles"].values() if v))
    lines = [f"# {QUESTION}", "", "Drafted by Krusgraph for " + where + f" in `{s['source']['schema']}`.", "",
             "**What it does.** For each invoice: its due date from its own terms, and how many days late it was paid. For what "
             "is open: how much is overdue today. For each customer: how much is overdue, how late it usually pays, whether that "
             "is getting worse, and how many invoices that rests on. Then a call list by one rule in plain words, with the simple "
             "list (most overdue first) beside it, and a look back at which of the two pointed at more money that stayed unpaid.", "",
             "**What it does not do.** It trains no model. It adds no amounts across currencies. It merges no customers. It "
             "makes up no due date. It shows what goes together, not why: you decide who to call.", ""]
    if s["found"]["caveats"]:
        lines += ["**Seen in the tables when this was drafted.**", *[f"- {c}" for c in s["found"]["caveats"]], ""]
    lines += ["Krusgraph wrote this notebook and ran nothing: you run it. It reads the tables named in the first cell and writes "
              f"`{s['output_schema']}.{OUTPUT[0]}` and `{s['output_schema']}.{OUTPUT[1]}`. Customer names are not read."]
    return "\n".join(lines)


def _params(s: dict) -> str:
    f = s["found"]
    if s["shape"] == "sap":
        p = {"tables": f["tables"], "columns": f["columns"], "client": f["client"], "joins": f["joins"]}
        extra = ['DEBIT = "S"                      # the value of SHKZG on a debit line (an invoice); every other value is a credit line',
                 "CREDIT_MEMO_TYPES = []           # document types (BLART) that are credit notes in your system; others on the credit side are payments",
                 "COMPANY_CODES = None             # e.g. ['1000']: only these company codes (BUKRS); None: all"]
    else:
        p = f["roles"]
        extra = []
    return "\n".join([
        f"SOURCE_SCHEMA = {_py(s['source']['schema'])}        # where the tables are",
        f"SCHEMAS_ENABLED = {s['source']['schemas_enabled']}",
        "# Which table and column plays which part. Krusgraph filled this in by name; change a name that is wrong, and",
        "# write None where your table has no such column.",
        "P = " + json.dumps(p, indent=4, ensure_ascii=False).replace(": null", ": None").replace(": true", ": True").replace(": false", ": False"),
        *extra,
        "AS_OF = None                     # 'YYYY-MM-DD' to read the ledger as of that day; None: today",
        f"MAX_LINES = {MAX_LINES}              # the counting is plain Python on the driver: stop above this many lines",
        f"OUTPUT_SCHEMA = {_py(s['output_schema'])}   # the two result tables go here, never into the source schema",
        "WRITE_OUTPUT = True              # False: compute and show, write no table",
        'TABLE_FORMAT = "delta"'])


HELPERS = '''def q(*parts):
    return ".".join("`" + p.replace("`", "``") + "`" for p in parts)


def source(table):
    return q(SOURCE_SCHEMA, table) if SCHEMAS_ENABLED else q(table)


def rows_of(frame):
    n = frame.count()
    if n > MAX_LINES:
        raise ValueError(f"{n} lines, more than MAX_LINES ({MAX_LINES}). Read fewer (one company, or from a later date) or "
                         "raise MAX_LINES if the driver has the memory. Nothing was counted.")
    return [r.asDict() for r in frame.collect()]'''

READ_SAP = '''# Read: the open and the cleared customer lines, each once. The customer's terms (KNB1) and the reversal (BKPF) are
# joined on their whole key, client column included, and the lines are counted before and after: a join that repeats
# a line would double what the customer owes, so the notebook stops instead.
''' + HELPERS + '''


T, C, J = P["tables"], P["columns"], P["joins"]
for needed in ("KUNNR", "BELNR", "SHKZG", "WRBTR", "AUGDT"):
    if not C.get(needed):
        raise ValueError(f"The ledger table has no column for {needed}. Name it in P['columns'], or nothing can be counted.")
if not (C.get("NETDT") or C.get("ZFBDT")):
    raise ValueError("The ledger table has neither ZFBDT (the baseline date) nor NETDT (the net due date): no due date can be read.")


def _on(alias, role, fields):
    j = J[role]
    pairs = [(C[f], j[f]) for f in fields] + ([(P["client"], j["client"])] if P.get("client") and j.get("client") else [])
    return " AND ".join(f"i.{q(a)} = {alias}.{q(b)}" for a, b in pairs)


def ledger(table):
    cols = [(f"i.{q(c)}" if c else "NULL") + f" AS {f}" for f, c in C.items()]
    joins = ""
    if T.get("customer_terms") and C.get("BUKRS"):
        cols.append(f"k.{q(J['customer_terms']['ZTERM'])} AS agreed_key")
        joins += f" LEFT JOIN {source(T['customer_terms'])} AS k ON {_on('k', 'customer_terms', ('KUNNR', 'BUKRS'))}"
    if T.get("documents") and C.get("BUKRS") and C.get("GJAHR"):
        cols.append(f"b.{q(J['documents']['STBLG'])} AS reversed_with")
        joins += f" LEFT JOIN {source(T['documents'])} AS b ON {_on('b', 'documents', ('BUKRS', 'BELNR', 'GJAHR'))}"
    where = ""
    if COMPANY_CODES and C.get("BUKRS"):
        where = f" WHERE i.{q(C['BUKRS'])} IN (" + ", ".join("'" + str(x).replace("'", "''") + "'" for x in COMPANY_CODES) + ")"
    plain = spark.sql(f"SELECT COUNT(*) AS n FROM {source(table)} AS i{where}").collect()[0][0]
    got = rows_of(spark.sql(f"SELECT {', '.join(cols)} FROM {source(table)} AS i{joins}{where}"))
    if len(got) != plain:
        raise ValueError(f"{table}: {plain} lines, but {len(got)} after joining the customer's terms and the documents. A line was "
                         "repeated, and what the customer owes would be counted more than once. Nothing was counted. Check that "
                         "KNB1 has one row per customer and company code and BKPF one per document.")
    return got


sap_rows = [r for t in (T.get("open"), T.get("cleared")) if t for r in ledger(t)]
lines = sap_lines(sap_rows, debit=DEBIT, credit_memo_types=tuple(CREDIT_MEMO_TYPES))
pairs = []
if T.get("customer_names"):                                  # the name itself is never read: only a one-way hash of it, made in Spark
    n = J["customer_names"]
    pairs = [(r["customer"], r["same"]) for r in rows_of(spark.sql(
        f"SELECT {q(n['KUNNR'])} AS customer, sha2(lower(trim({q(n['NAME1'])})), 256) AS same FROM {source(T['customer_names'])}"))]
print(len(lines), "ledger lines read;", len(pairs), "customer numbers compared")'''

READ_TABLES = '''# Read: the invoice table and the payments table, each once and never joined to each other: a payment is taken off
# its invoice in Python, by the invoice it names, so an invoice with three payments is still one invoice.
''' + HELPERS + '''


def select(role, fields):
    r = P[role]
    cols = ", ".join((q(r[f]) if r.get(f) else "NULL") + f" AS {f}" for f in fields)
    return rows_of(spark.sql(f"SELECT {cols} FROM {source(r['table'])}"))


I = P["invoices"]
for needed in ("invoice", "customer", "invoice_date", "amount"):
    if not I.get(needed):
        raise ValueError(f"No column is named for the invoice's {needed.replace('_', ' ')}. Name it in P['invoices'].")
if not (I.get("due_date") or I.get("terms_days")):
    raise ValueError("The invoice table has neither a due date nor the terms in days. Name one of them in P['invoices'].")
if not P.get("payments"):
    raise ValueError("No payments table is named in P['payments']: without it nothing is known about when an invoice was paid.")
invoice_rows = select("invoices", ["invoice", "customer", "invoice_date", "due_date", "terms_days", "amount", "currency", "cancelled",
                                   "credit_for", "disputed", "order_terms_days"])
payment_rows = select("payments", ["invoice", "customer", "paid_date", "amount", "currency"])
customer_rows, pairs = [], []
if P.get("customers") and P["customers"].get("customer"):
    customer_rows = select("customers", ["customer", "terms_days"])
    for col in P["customers"].get("same_company") or []:     # the value itself is never read: only a one-way hash of it, made in Spark
        pairs += [(r["customer"], col + ":" + r["same"]) for r in rows_of(spark.sql(
            f"SELECT {q(P['customers']['customer'])} AS customer, sha2(lower(trim(CAST({q(col)} AS STRING))), 256) AS same "
            f"FROM {source(P['customers']['table'])} WHERE {q(col)} IS NOT NULL AND trim(CAST({q(col)} AS STRING)) <> ''"))]
lines = table_lines(invoice_rows, payment_rows, customer_rows)
print(len(invoice_rows), "invoice rows and", len(payment_rows), "payment rows read;", len(customer_rows), "customers")'''

RUN = '''# Count, and say what was found. Every sentence below is printed by the code above; nothing is estimated.
import datetime as _dt

today = as_date(AS_OF) or _dt.date.today()
R = report(lines, today, pairs)
for sentence in said(R):
    print("-", sentence)


def show(rows, columns):
    print("  " + " | ".join(columns))
    for r in rows:
        print("  " + " | ".join("" if r.get(c) is None else (f"{r[c]:,.2f}" if isinstance(r[c], float) else str(r[c])) for c in columns))


COLUMNS = ["customer", "overdue", "later_than_usual", "invoices_overdue", "oldest_days", "usual_days_late", "invoices", "trend", "blocked"]
for cur, x in R["lists"].items():
    print()
    print(f"The call list, {cur or 'one currency'}: the rule")
    show(x["rule"][:CALL_TOP], COLUMNS)
    print(f"Beside it, {cur or 'one currency'}: most overdue first")
    show(x["simple"][:CALL_TOP], COLUMNS)
if R["terms"]["by_customer"]:
    print()
    print("Promised longer on the invoice than in the customer's own terms (late: by the invoice's terms):")
    show(R["terms"]["by_customer"], ["customer", "invoices", "longer_terms", "extra_days", "late", "promised_longer"])
print()
print("Open amounts by age, per currency:")
for cur, row in R["ages"].items():
    print("  " + (cur or "one currency") + ": " + "; ".join(f"{k} {v:,.2f}" for k, v in row.items()))'''

WRITE = '''# Output: two Delta tables in OUTPUT_SCHEMA, marked as written by this notebook (table property {mark}); a table of
# the same name without that mark is never replaced.
OWNER = {owner}


def ours_or_absent(name):
    if not spark.catalog.tableExists(name):
        return True
    props = {{r[0]: r[1] for r in spark.sql(f"SHOW TBLPROPERTIES {{name}}").collect()}}
    return props.get("{mark}") == OWNER


def write(table, rows, schema):
    name = q(OUTPUT_SCHEMA, table) if SCHEMAS_ENABLED else q(OUTPUT_SCHEMA + "_" + table)
    if not ours_or_absent(name):
        raise ValueError(f"{{name}} exists and was not written by this notebook; nothing was written. Choose another OUTPUT_SCHEMA.")
    if SCHEMAS_ENABLED:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {{q(OUTPUT_SCHEMA)}}")
    spark.createDataFrame(rows, schema).write.format(TABLE_FORMAT).mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)
    spark.sql(f"ALTER TABLE {{name}} SET TBLPROPERTIES ('{mark}' = '{{OWNER}}')")
    print(name, len(rows), "rows written")


def _f(v):
    return None if v is None else float(v)


customer_rows_out, place = [], {{}}
for cur, x in R["lists"].items():
    for n, r in enumerate(x["simple"], 1):
        place[(cur, r["customer"])] = n
    for n, r in enumerate(x["rule"], 1):
        customer_rows_out.append((str(today), r["customer"], cur, n, place[(cur, r["customer"])], _f(r["overdue"]), _f(r["later_than_usual"]),
                                  int(r["invoices_overdue"]), int(r["oldest_days"]), _f(r["usual_days_late"]), int(r["invoices"]),
                                  r["trend"], _f(r["blocked"]), _f(r["not_due"])))
open_rows_out = [(str(today), r["customer"], r["invoice"], r["currency"], _f(r["open"]), str(r["due"]), int(r["days_overdue"]), r["blocked"],
                  None if r["expected_paid"] is None else str(r["expected_paid"])) for r in R["expected"]]
if not WRITE_OUTPUT:
    print("WRITE_OUTPUT = False: nothing was written")
else:
    write({customers}, customer_rows_out,
          "as_of string, customer string, currency string, place_by_rule int, place_by_overdue int, overdue double, later_than_usual double, "
          "invoices_overdue int, oldest_days_overdue int, usual_days_late double, paid_invoices int, trend string, blocked double, not_due double")
    write({invoices}, open_rows_out,
          "as_of string, customer string, invoice string, currency string, open double, due string, days_overdue int, blocked string, "
          "expected_paid string")'''

MEASURE = '''# Measure it yourself, before and after. Note these numbers today. In three months run the notebook again and compare.
M = R["measure"]
for cur, m in M.items():
    if m["days_late_weighted"] is None:
        continue
    print(f"{cur or 'one currency'}, the {m['invoices']} invoices paid in the last {MEASURE_MONTHS} months: paid {m['days_late_weighted']} days "
          f"late on average, counted by amount; {m['share_very_late']:.1%} of the amount was paid more than {VERY_LATE} days late.")
print("""Other things change these two numbers too: the season, one large customer, new terms, a price rise, who was invoiced.
So a change after three months is not proof that the calls did it. The fair test: call every second customer on the
list, leave the others as before, and compare the two halves after three months.""")'''


def spec(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    found = find(plan)
    if found is None:
        raise PlanInputError("A2 needs SAP's customer ledger (BSID, BSAD) or an invoice table with a payments table; neither is in this schema")
    if found["missing"]:
        raise PlanInputError("A2 is not ready on this data: missing " + "; ".join(found["missing"]))
    if output_schema.lower() in {str(info.get("schema") or "").lower(), "dbo"}:
        raise PlanInputError("output_schema must be a schema of its own, not the source schema or dbo")
    owner = f"{info.get('item_id') or info.get('item_name') or 'lakehouse'}/{info.get('schema') or 'dbo'}/{ANALYSIS}"
    return {"analysis": ANALYSIS, "name": QUESTION, "shape": found["shape"], "found": found, "owner": owner, "output_schema": output_schema,
            "source": {"schema": info.get("schema") or "dbo", "schemas_enabled": bool(info.get("schemas_enabled", True)),
                       "item_name": info.get("item_name") or "", "workspace_id": info.get("workspace_id") or "",
                       "item_id": info.get("item_id") or ""}}


def cells(s: dict) -> list[tuple[str, str]]:
    return [("markdown", _intro(s)), ("parameters", _params(s)), ("code", CORE),
            ("code", READ_SAP if s["shape"] == "sap" else READ_TABLES), ("code", RUN),
            ("code", WRITE.format(mark=MARK, owner=_py(s["owner"]), customers=_py(OUTPUT[0]), invoices=_py(OUTPUT[1]))),
            ("code", MEASURE)]


def notebook_source(s: dict) -> str:
    src = s["source"]
    return _nb.fabric_source(cells(s), _nb.notebook_metadata(src["workspace_id"], src["item_id"], src["item_name"]))


STEPS = ("read the ledger lines once each (no invoice is joined to its payments; a join that repeats a line stops the notebook)",
         "due date from the invoice's own terms; days late per paid invoice; what is open and overdue today",
         "per customer: overdue, how late it usually pays, whether that is getting worse, and how many invoices it rests on",
         "the call list by one rule in plain words, and the simple list (most overdue first) beside it",
         "a look back: which of the two lists pointed at more money that stayed unpaid; a guess for open invoices, kept only if it beat "
         "the customer's own usual delay on later months",
         "late, or promised longer: the invoice's terms against the customer's",
         "two numbers to note today and compare in three months")


def draft(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    """analysis_notebook_draft's answer for A2: the steps and the notebook source; creates nothing, runs nothing."""
    s = spec(plan, info, output_schema)
    tables = ([t for t in s["found"]["tables"].values() if t] if s["shape"] == "sap" else
              [v["table"] for v in s["found"]["roles"].values() if v])
    return {"summary": f"{ANALYSIS} {QUESTION} A notebook that reads {', '.join(tables)} and writes {output_schema}.{OUTPUT[0]} and "
                       f"{output_schema}.{OUTPUT[1]}; nothing was created or run",
            "analysis": ANALYSIS, "shape": s["shape"], "caveats": s["found"]["caveats"], "steps": list(STEPS),
            "notebook": {"path": "notebook-content.py", "format": "fabricGitSource", "content": notebook_source(s)},
            "run": ["In Fabric: import the notebook (or paste the cells), attach it to the lakehouse that holds the tables, and run "
                    "it yourself. Krusgraph created nothing and ran nothing on your data.",
                    "The counting is plain Python in the notebook: no model is trained and no library beyond Spark is needed."],
            "note": "Unit-tested on an invented ledger in both shapes; not yet run in Fabric. It shows what goes together, not why."}
