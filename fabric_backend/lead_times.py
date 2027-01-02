"""VALUE2 (2 January 2027): "Do our suppliers deliver when they say?", a notebook draft behind KRUSGRAPH_SUPPLIER_LEAD_TIMES.

Off by default; off, every answer is byte for byte as before. On:

    plan_part(plan)                      analysis_plan adds `supplier_lead_times`: which tables carry the question and
                                         what is missing
    draft(plan, info, output_schema)     analysis_notebook_draft with analysis "LEAD_TIMES" answers with the notebook

It reads SAP's purchasing tables as the SAP pack knows them: EKKO (order header: supplier, date), EKPO (order line),
EKET (schedule lines: the promised date and quantity) and EKBE (the order history: goods receipts). Each table is read
once and nothing is joined in SQL: a join of order lines, schedule lines and receipts repeats the line once per
schedule line and once per receipt. The counting is lead_times_core.py, plain Python held in the notebook as one cell.
It counts days; it forecasts nothing and trains no model.

The field names are as SAP Help Portal lists them on the pages named in the docs page's Sources (read 2 January 2027):
EKKO-BEDAT, -AEDAT, -LIFNR, -BSTYP; EKPO-MATNR, -WERKS, -MENGE, -ELIKZ, -PSTYP, -WEPOS; EKET-ETENR, -EINDT, -SLFDT,
-MENGE; EKBE-VGABE (1 is a goods receipt), -SHKZG (S in, H out), -BWART (101 and its cancellation 102; returns 122 and
161), -BUDAT, -CPUDT, -MENGE. Which item categories are services differs between systems: the notebook leaves out the
lines whose goods receipt indicator (WEPOS) is empty, and the person can name categories in the first cell.
"""
from __future__ import annotations

from pathlib import Path

from . import counting_notebooks as N

SWITCH = "KRUSGRAPH_SUPPLIER_LEAD_TIMES"
KEY = "supplier_lead_times"
ANALYSIS = "LEAD_TIMES"
NAMES = (ANALYSIS, "SUPPLIER_LEAD_TIMES")
QUESTION = "Do our suppliers deliver when they say?"
OUTPUT = ("lead_times_suppliers", "lead_times_supplier_items", "lead_times_open_lines")
MONDAY = ("On Monday: open the overdue lines of the first supplier on the list, ask the supplier for a date for each, and write the "
          "answers down.")
CORE = Path(__file__).with_name("lead_times_core.py").read_text(encoding="utf-8")
FIELDS = {"headers": ("EBELN", "LIFNR", "BEDAT", "AEDAT", "BSTYP", "BSART"),
          "items": ("EBELN", "EBELP", "MATNR", "WERKS", "MENGE", "LOEKZ", "ELIKZ", "PSTYP", "WEPOS"),
          "schedule": ("EBELN", "EBELP", "ETENR", "EINDT", "SLFDT", "MENGE"),
          "history": ("EBELN", "EBELP", "VGABE", "SHKZG", "BWART", "BUDAT", "CPUDT", "MENGE", "BELNR", "BUZEI")}
NEEDED = {"headers": ("EBELN", "LIFNR"), "items": ("EBELN", "EBELP", "MENGE"), "schedule": ("EBELN", "EBELP", "EINDT", "MENGE"),
          "history": ("EBELN", "EBELP", "VGABE", "SHKZG", "MENGE")}
SAP = {"headers": "EKKO", "items": "EKPO", "schedule": "EKET", "history": "EKBE"}


def enabled(environ=None) -> bool:
    return N.on(SWITCH, environ)


def find(plan) -> dict | None:
    by = N.sap_tables(plan, SAP.values())
    if not any(by.values()):
        return None
    tables = {role: by[t] for role, t in SAP.items()}
    cols = {role: N.columns(plan, tables[role], FIELDS[role]) for role in SAP}
    missing = [f"{SAP[role]} ({what})" for role, what in (("headers", "order headers: the supplier and the order date"), ("items", "order lines"),
                                                          ("history", "the order history: the goods receipts")) if not tables[role]]
    for role in SAP:
        if tables[role]:
            missing += [f"{tables[role]}: a column for {f}" for f in NEEDED[role] if not cols[role].get(f)]
    if tables["headers"] and not (cols["headers"].get("BEDAT") or cols["headers"].get("AEDAT")):
        missing.append(f"{tables['headers']}: the order date (BEDAT or AEDAT)")
    if tables["history"] and not (cols["history"].get("BUDAT") or cols["history"].get("CPUDT")):
        missing.append(f"{tables['history']}: the day of the receipt (BUDAT or CPUDT)")
    said = []
    if not tables["schedule"]:
        said.append("EKET (schedule lines) is not in the schema: no promised date is known, so days are counted and on time or late is not")
    for role, f, why in (("items", "LOEKZ", "deleted order lines cannot be left out"),
                         ("items", "ELIKZ", "a line closed with less than was ordered looks overdue for ever"),
                         ("items", "WEPOS", "lines that expect no goods receipt (services) look as if they were never delivered: name their item "
                                            "categories in the first cell"),
                         ("schedule", "SLFDT", "a delivery date that was changed cannot be compared with the statistical delivery date"),
                         ("history", "BWART", "a return to the supplier cannot be told from a cancelled receipt")):
        if tables[role] and not cols[role].get(f):
            said.append(f"{f} is not in {tables[role]}: {why}")
    return {"tables": tables, "columns": cols, "missing": missing, "caveats": said}


def plan_part(plan) -> dict:
    """What analysis_plan adds under `supplier_lead_times` (only with the switch on): names only, nothing counted."""
    f = find(plan)
    if f is None:
        return N.missing_part(QUESTION, "SAP's purchasing tables: EKKO (order headers), EKPO (order lines), EKBE (the order history with "
                              "the goods receipts), and EKET (schedule lines) for the promised date",
                              "Land the four tables, then ask analysis_plan again.")
    ready = not f["missing"]
    return {"question": QUESTION, "readiness": "ready" if ready else "missing", "uses": {k: v for k, v in f["tables"].items() if v},
            "missing": f["missing"], "caveats": f["caveats"], "rule": N.RULE_WORDS, "on_monday": MONDAY,
            "next_step": (f"analysis_notebook_draft with analysis {ANALYSIS}: a notebook you run in Fabric; it writes "
                          + ", ".join(OUTPUT) + " in a schema of its own" if ready else "Land what is missing, then ask again.")}


# ------------------------------------------------------------------ the notebook's cells ------------------------------
def _intro(s: dict) -> str:
    f = s["found"]
    lines = [f"# {QUESTION}", "", "Drafted by Krusgraph for SAP's purchasing tables "
             + ", ".join(f"`{t}`" for t in f["tables"].values() if t) + f" in `{s['source']['schema']}`.", "",
             "**What it does.** For each schedule line of each order line: the day the whole ordered quantity had been received, "
             "the days from the order to that day, and how that day compares with the promised date. Per supplier, and per "
             "supplier and item: the middle value of those days, the spread, and the share of lines that were there on the "
             "promised date. A line that is past its promised date and not fully received is in the count as late.", "",
             "**Beside it, the simple count.** The same share counted from the first goods receipt of each line, without the "
             "lines that have no receipt. The notebook says when the two give the same order of suppliers.", "",
             "**What it does not do.** It forecasts nothing and trains no model. It does not say why a delivery was late, and "
             "it does not know whether the promised date was ever agreed with the supplier. You decide what to do.", ""]
    if f["caveats"]:
        lines += ["**Seen in the tables when this was drafted.**", *[f"- {c}" for c in f["caveats"]], ""]
    lines += ["Krusgraph wrote this notebook and ran nothing: you run it. It reads the tables named in the first cell and writes "
              + ", ".join(f"`{s['output_schema']}.{o}`" for o in OUTPUT) + "."]
    return "\n".join(lines)


def _params(s: dict) -> str:
    return "\n".join([
        N.head(s),
        'ORDER_DATE = "BEDAT"             # the day the order counts from: BEDAT (the date of the purchasing document) or AEDAT',
        'RECEIPT_DATE = "BUDAT"           # the day goods count as received: BUDAT (posting date) or CPUDT (the day it was entered)',
        'PROMISE = "delivery"             # the promise: "delivery" (EKET.EINDT) or "statistical" (EKET.SLFDT, the statistical delivery date)',
        'GOODS_RECEIPT = "1"              # the value of EKBE.VGABE on a goods receipt; other rows (invoices) are not receipts',
        'DEBIT = "S"                      # the value of EKBE.SHKZG on a receipt; the other side takes the quantity out again',
        'RETURNS = ["122", "161"]         # movement types (BWART) that are returns to the supplier in your system',
        'RETURN_CANCELS = ["123", "162"]  # ... and the movement types that cancel them',
        "NO_RECEIPT_CATEGORIES = []       # item categories (EKPO.PSTYP) that never get a goods receipt in your system, e.g. services",
        "ORDER_CATEGORIES = None          # e.g. ['F']: only these document categories (EKKO.BSTYP); None: all. The notebook prints the ones it finds",
        "COMPANY_PLANTS = None            # e.g. ['1000']: only these plants (EKPO.WERKS); None: all",
        N.tail(s)])


READ = '''# Read: each table once. Nothing is joined in SQL: an order line with three schedule lines and four receipts would
# come back as twelve rows. The header is matched to its lines in Python, by the order number (and the client).
''' + N.HELPERS + '''


for role, fields in (("headers", ("EBELN", "LIFNR")), ("items", ("EBELN", "EBELP", "MENGE")), ("history", ("EBELN", "EBELP", "VGABE", "SHKZG", "MENGE"))):
    if not P["tables"].get(role):
        raise ValueError(f"No table is named for {role}. Name it in P['tables'], or nothing can be counted.")
    for needed in fields:
        if not P["columns"][role].get(needed):
            raise ValueError(f"{P['tables'][role]} has no column for {needed}. Name it in P['columns']['{role}'].")
headers, items, history = read("headers"), read("items"), read("history")
schedule_rows = read("schedule") if P["tables"].get("schedule") else []
if len({text(h.get("client")) for h in headers}) <= 1:      # one client: the order number alone names the order
    for row in headers + items + schedule_rows + history:
        row.pop("client", None)
seen = {}
for h in headers:
    seen[text(h.get("BSTYP"))] = seen.get(text(h.get("BSTYP")), 0) + 1
print("Document categories (EKKO.BSTYP) and their orders:", seen)
if ORDER_CATEGORIES:
    headers = [h for h in headers if text(h.get("BSTYP")) in ORDER_CATEGORIES]
if COMPANY_PLANTS:
    items = [i for i in items if text(i.get("WERKS")) in COMPANY_PLANTS]
keys = [(text(h.get("client")), text(h.get("EBELN"))) for h in headers]
if len(keys) != len(set(keys)):
    raise ValueError(f"{P['tables']['headers']}: an order number is there more than once. Every line of it would be counted more than "
                     "once. Nothing was counted. Check the client column and that the table is one copy.")
orders, without_header = sap_orders(headers, items, order_date=ORDER_DATE)
schedule = sap_schedule(schedule_rows)
receipts, not_receipts = sap_receipts(history, goods_receipt=GOODS_RECEIPT, debit=DEBIT, receipt_date=RECEIPT_DATE)
print(len(orders), "order lines,", len(schedule), "schedule lines,", len(receipts), "goods movements;", not_receipts,
      "rows of the order history are not goods receipts (invoices and the like) and are left out;", without_header,
      "order lines have no header among the orders read")'''

RUN = '''# Count, and say what was found. Every sentence below is printed by the code above; nothing is estimated.
import datetime as _dt

today = as_date(AS_OF) or _dt.date.today()
rows, notes = build(orders, schedule, receipts, today, promise=PROMISE, returns=tuple(RETURNS), return_cancels=tuple(RETURN_CANCELS),
                    no_receipt_categories=tuple(NO_RECEIPT_CATEGORIES))
R = report(rows, notes, today)
for sentence in said(R):
    print("-", sentence)
COLUMNS = ["supplier", "lines", "on_time", "overdue", "share_on_time", "days", "days_from", "days_to", "days_longest", "usually_late",
           "simple_share_on_time"]
print()
print("Suppliers, the fewest lines on time first. The rule:", RULE)
show(R["rule"], COLUMNS)
print("Beside it, the simple count:", SIMPLE)
show(R["simple"], ["supplier", "simple_lines", "simple_on_time", "simple_share_on_time", "simple_days"])
if R["few"]:
    print(f"Too few lines to say (fewer than {MIN_LINES}):")
    show(R["few"], COLUMNS)
print()
print(f"Per supplier and item, where there are {MIN_LINES} lines or more ({R['items_too_few']} pairs have fewer and are not shown):")
show(sorted(R["items"], key=lambda i: (i["share_on_time"] if i["share_on_time"] is not None else 2, i["supplier"], i["material"])),
     ["supplier", "material", "lines", "on_time", "overdue", "share_on_time", "days", "days_from", "days_to"])
print()
print("Past the promised date and not fully received, the oldest first:")
show(R["overdue"][:50], ["supplier", "order", "item", "line", "material", "promised", "overdue_days", "quantity", "received"])'''

WRITE_ROWS = '''

place = {s["supplier"]: n for n, s in enumerate(R["simple"], 1)}
supplier_rows = [(str(today), s["supplier"], n if s["enough"] else None, place.get(s["supplier"]), int(s["lines"]), int(s["on_time"]),
                  int(s["overdue"]), _f(s["share_on_time"]), _f(s["days"]), _f(s["days_from"]), _f(s["days_to"]), _f(s["days_longest"]),
                  _f(s["usually_late"]), _f(s["simple_share_on_time"]), _f(s["simple_days"]))
                 for n, s in enumerate(R["rule"] + R["few"], 1)]
item_rows = [(str(today), i["supplier"], i["material"], int(i["lines"]), int(i["on_time"]), int(i["overdue"]), _f(i["share_on_time"]),
              _f(i["days"]), _f(i["days_from"]), _f(i["days_to"]), _f(i["days_longest"])) for i in R["items"]]
open_rows = [(str(today), r["supplier"], r["order"], r["item"], r["line"], r["material"], r["plant"], _s(r["ordered"]), _s(r["promised"]),
              int(r["overdue_days"]), _f(r["quantity"]), _f(r["received"])) for r in R["overdue"]]
if not WRITE_OUTPUT:
    print("WRITE_OUTPUT = False: nothing was written")
else:
    write({suppliers}, supplier_rows,
          "as_of string, supplier string, place_by_rule int, place_by_simple_count int, lines int, on_time int, overdue int, "
          "share_on_time double, days double, days_from double, days_to double, days_longest double, usually_days_late double, "
          "simple_share_on_time double, simple_days double")
    write({items}, item_rows,
          "as_of string, supplier string, material string, lines int, on_time int, overdue int, share_on_time double, days double, "
          "days_from double, days_to double, days_longest double")
    write({open_lines}, open_rows,
          "as_of string, supplier string, purchase_order string, item string, schedule_line string, material string, plant string, "
          "ordered string, promised string, overdue_days int, quantity double, received double")'''

MEASURE = '''# Measure it yourself, before and after. Note these two numbers today. In three months run the notebook again and compare.
M = R["measure"]
if M["share_on_time"] is not None:
    print(f"Of the {M['lines']} schedule lines promised in the last {MEASURE_MONTHS} months, {M['share_on_time']:.0%} were fully received "
          f"on or before the promised date. {M['overdue_now']} lines are past their promised date and not fully received today.")
print("""Other things change these two numbers too: the season, one large order, a new supplier, a changed promised date,
and how fast goods receipts are entered. So a change after three months is not proof that what you did caused it.
The fair test: take it up with every second supplier on the list, leave the others as before, and compare the two
halves after three months.""")
print(MONDAY)'''


def spec(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    return N.spec(find(plan), info, output_schema, ANALYSIS, QUESTION, "SAP's purchasing tables EKKO, EKPO and EKBE (and EKET for the promised date)")


def cells(s: dict) -> list[tuple[str, str]]:
    write = N.write_cell(s, WRITE_ROWS, suppliers=OUTPUT[0], items=OUTPUT[1], open_lines=OUTPUT[2])
    return [("markdown", _intro(s)), ("parameters", _params(s)), ("code", CORE), ("code", READ), ("code", RUN), ("code", write),
            ("code", f"MONDAY = {N.py(MONDAY)}\n" + MEASURE)]


def notebook_source(s: dict) -> str:
    return N.source_text(s, cells(s))


STEPS = ("read the four tables once each; nothing is joined in SQL, so no order line is repeated by its schedule lines or receipts",
         "cancelled goods receipts are taken off the receipt before them; returns keep the day of the receipt; invoice rows are not receipts",
         "each schedule line is delivered on the day its whole quantity has been received; days from the order, and days against the promise",
         "per supplier, and per supplier and item: the middle value, the spread and the share on time, with overdue lines counted as late",
         "the simple count beside it (first receipt, lines without receipt left out), and whether the order of suppliers is the same",
         "two numbers to note today and compare in three months")


def draft(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    s = spec(plan, info, output_schema)
    return N.answer(s, cells(s), OUTPUT, STEPS, MONDAY)
