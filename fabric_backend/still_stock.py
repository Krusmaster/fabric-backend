"""VALUE2 (2 January 2027): "What lies still in the warehouse?", a notebook draft behind KRUSGRAPH_STILL_STOCK.

Off by default; off, every answer is byte for byte as before. On:

    plan_part(plan)                      analysis_plan adds `still_stock`: which tables carry the question and what is missing
    draft(plan, info, output_schema)     analysis_notebook_draft with analysis "STILL_STOCK" answers with the notebook

It reads SAP's inventory tables as the SAP pack knows them, and the pack knows them only with KRUSGRAPH_SAP_MODULES on:
the goods movements (MATDOC in SAP S/4HANA, or MSEG with MKPF for the posting date), the stock per storage location
(MARD) and the valuation (MBEW). Each table is read once and nothing is joined in SQL: stock is a level, and a join
with the movements repeats it once per movement. The counting is still_stock_core.py, plain Python held in the notebook
as one cell. It counts days and multiplies stock by price; it forecasts nothing, trains no model and proposes no
stock level. It is a list to look at, not a check of reorder points.

The field names are as SAP Help Portal lists them on the pages named in the docs page's Sources (read 1 and 2 January
2027): MSEG and MATDOC BWART, MATNR, WERKS, LGORT, SHKZG (S adds, H takes), MENGE (base unit); MKPF-BUDAT; MATDOC
RECORD_TYPE (MDOC is a document line), CANCELLED, REVERSAL_MOVEMENT; MARD LABST, INSME, SPEME, EINME, UMLME, RETME;
MBEW BWKEY, BWTAR, VPRSV (S standard price, V moving average price), STPRS, VERPR, PEINH, LBKUM, SALK3.
"""
from __future__ import annotations

from pathlib import Path

from . import counting_notebooks as N

SWITCH = "KRUSGRAPH_STILL_STOCK"
MODULES = "KRUSGRAPH_SAP_MODULES"
KEY = "still_stock"
ANALYSIS = "STILL_STOCK"
NAMES = (ANALYSIS, "STILLSTOCK")
QUESTION = "What lies still in the warehouse?"
OUTPUT = ("still_stock_items", "still_stock_plants")
MONDAY = ("On Monday: take the ten items highest on the list to the person who plans them, and write one of four beside each: use "
          "it, move it, sell it or scrap it.")
CORE = Path(__file__).with_name("still_stock_core.py").read_text(encoding="utf-8")
FIELDS = {"movements": ("MBLNR", "MJAHR", "ZEILE", "BUDAT", "BWART", "MATNR", "WERKS", "SHKZG", "MENGE", "RECORD_TYPE", "CANCELLED",
                        "REVERSAL_MOVEMENT"),
          "headers": ("MBLNR", "MJAHR", "BUDAT"),
          "stock": ("MATNR", "WERKS", "LGORT", "LABST", "INSME", "SPEME", "EINME", "UMLME", "RETME"),
          "prices": ("MATNR", "BWKEY", "BWTAR", "VPRSV", "STPRS", "VERPR", "PEINH", "LBKUM", "SALK3")}
NEEDED = {"movements": ("BWART", "MATNR", "WERKS", "SHKZG", "MENGE"), "headers": ("MBLNR", "MJAHR", "BUDAT"),
          "stock": ("MATNR", "WERKS", "LABST"), "prices": ("MATNR", "BWKEY")}
WANTED = ("MATDOC", "MSEG", "MKPF", "MARD", "MBEW")


def enabled(environ=None) -> bool:
    return N.on(SWITCH, environ)


def find(plan) -> dict | None:
    by = N.sap_tables(plan, WANTED)
    if not any(by.values()):
        return None
    lines = by["MATDOC"] or by["MSEG"]
    tables = {"movements": lines, "headers": None if by["MATDOC"] else by["MKPF"], "stock": by["MARD"], "prices": by["MBEW"]}
    cols = {role: N.columns(plan, tables[role], FIELDS[role]) for role in tables}
    missing = []
    if not lines:
        missing.append("the goods movements: MATDOC (SAP S/4HANA), or MSEG with MKPF")
    elif not by["MATDOC"] and not cols["movements"].get("BUDAT") and not tables["headers"]:
        missing.append("MKPF (the posting date of the movements in MSEG)")
    if not tables["stock"]:
        missing.append("MARD (the stock per storage location)")
    for role in tables:
        if tables[role]:
            missing += [f"{tables[role]}: a column for {f}" for f in NEEDED[role] if not cols[role].get(f)]
    if lines and by["MATDOC"] and not cols["movements"].get("BUDAT"):
        missing.append(f"{lines}: the posting date (BUDAT)")
    said = []
    if not tables["prices"]:
        said.append("MBEW (the valuation) is not in the schema: the list has days and quantities, and every value is unknown")
    if lines and not by["MATDOC"]:
        said.append(f"{lines} does not say which lines were cancelled: a cancellation is matched to the movement before it by its "
                    "movement type (the list CANCELS in the first cell)")
    if by["MATDOC"] and not cols["movements"].get("RECORD_TYPE"):
        said.append(f"RECORD_TYPE is not in {lines}: rows that are not document lines cannot be left out")
    return {"tables": tables, "columns": cols, "missing": missing, "caveats": said}


def plan_part(plan) -> dict:
    """What analysis_plan adds under `still_stock` (only with the switch on): names only, nothing counted."""
    f = find(plan)
    if f is None:
        part = N.missing_part(QUESTION, "SAP's inventory tables: the goods movements (MATDOC, or MSEG with MKPF), MARD (the stock per "
                              "storage location) and MBEW (the valuation)", "Land the tables, then ask analysis_plan again.")
        if not N.on(MODULES):
            part["needs_switch"] = (f"{MODULES} is off: Krusgraph knows SAP's inventory tables only with it on. Ask the person who runs "
                                    "the server to turn it on, then ask again.")
        return part
    ready = not f["missing"]
    return {"question": QUESTION, "readiness": "ready" if ready else "missing", "uses": {k: v for k, v in f["tables"].items() if v},
            "missing": f["missing"], "caveats": f["caveats"], "rule": N.RULE_WORDS, "on_monday": MONDAY,
            "next_step": (f"analysis_notebook_draft with analysis {ANALYSIS}: a notebook you run in Fabric; it writes "
                          + " and ".join(OUTPUT) + " in a schema of its own" if ready else "Land what is missing, then ask again.")}


# ------------------------------------------------------------------ the notebook's cells ------------------------------
def _intro(s: dict) -> str:
    f = s["found"]
    lines = [f"# {QUESTION}", "", "Drafted by Krusgraph for SAP's inventory tables "
             + ", ".join(f"`{t}`" for t in f["tables"].values() if t) + f" in `{s['source']['schema']}`.", "",
             "**What it does.** For each item and plant with stock: the stock, its value (stock times the price of one unit), "
             "and the days since the item was last used. Use is a movement that takes from stock and is not a transfer, a "
             "scrapping or a cancellation. An item with stock and no use for `DAYS_STILL` days is on the list, the highest "
             "value first, per plant.", "",
             "**Beside it, the simple list.** Items with stock and no goods movement of any kind for the same number of days. "
             "The notebook says when the two lists name the same items.", "",
             "**What it does not do.** It forecasts nothing and trains no model. It does not say what the stock should be, and "
             "it does not know why an item lies there: a spare part kept for a breakdown is meant to. Name those in the first "
             "cell. You decide what to do with the list.", ""]
    if f["caveats"]:
        lines += ["**Seen in the tables when this was drafted.**", *[f"- {c}" for c in f["caveats"]], ""]
    lines += ["Krusgraph wrote this notebook and ran nothing: you run it. It reads the tables named in the first cell and writes "
              + " and ".join(f"`{s['output_schema']}.{o}`" for o in OUTPUT) + "."]
    return "\n".join(lines)


def _params(s: dict) -> str:
    from . import still_stock_core as C
    return "\n".join([
        N.head(s),
        f"DAYS_STILL = {C.STILL_DAYS}                 # no use for this many days: the item lies still",
        f"DAYS_NEW = {C.NEW_DAYS}                    # first seen less than this many days ago: new, shown apart",
        "EXPECTED_STILL = []              # items that should lie still (spare parts kept for a breakdown), e.g. ['SP-01']; shown apart",
        "PLANTS = None                    # e.g. ['1000']: only these plants (WERKS); None: all",
        'POSTING_DATE = "BUDAT"           # the day a movement counts on',
        'DEBIT = "S"                      # the value of SHKZG on a line that adds to stock; the other side takes from it',
        f"TRANSFER_TYPES = {N.py(list(C.TRANSFERS))}",
        "#                                  movement types (BWART) that move stock inside the company: not use",
        f"SCRAP_TYPES = {N.py(list(C.SCRAP))}      # movement types that scrap: taken from stock, and not use",
        f"CANCELS = {N.py(C.REVERSAL_OF)}",
        "#                                  movement types that cancel another one. The notebook prints every type it finds and",
        "#                                  how it read it; a type of your own that is missing here is read by its direction",
        "VALUATION_AREA_OF = {}           # {plant: valuation area} where they differ; a plant not named is its own valuation area",
        'STOCK_FROM = "table"             # "table": the stock columns of MARD. "movements": the sum of the movements read, which',
        "#                                  is the stock only when the history read is complete",
        N.tail(s)])


READ = '''# Read: each table once. Nothing is joined in SQL: stock is a level, and a join with the movements would repeat it
# once per movement. The posting date of an MSEG line is matched from MKPF in Python, by document number and year.
''' + N.HELPERS + '''


for role, fields in NEEDED.items():
    if role in ("movements", "stock") and not P["tables"].get(role):
        raise ValueError(f"No table is named for {role}. Name it in P['tables'], or nothing can be counted.")
    for needed in fields if P["tables"].get(role) else ():
        if not P["columns"][role].get(needed):
            raise ValueError(f"{P['tables'][role]} has no column for {needed}. Name it in P['columns']['{role}'].")
lines = read("movements")
heads = read("headers") if P["tables"].get("headers") else None
stock_rows, price_rows = read("stock"), (read("prices") if P["tables"].get("prices") else [])
if heads is not None:
    keys = [(text(h.get("client")), text(h.get("MBLNR")), text(h.get("MJAHR"))) for h in heads]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{P['tables']['headers']}: a document number and year is there more than once. Nothing was counted. Check the "
                         "client column and that the table is one copy.")
keys = [(text(r.get("client")), text(r.get("MATNR")), text(r.get("WERKS")), text(r.get("LGORT"))) for r in stock_rows]
if len(keys) != len(set(keys)):
    raise ValueError(f"{P['tables']['stock']}: an item, plant and storage location is there more than once. Its stock would be counted "
                     "more than once. Nothing was counted. Check the client column and that the table is one copy.")
if len({text(r.get("client")) for r in stock_rows}) > 1:
    raise ValueError(f"{P['tables']['stock']} holds more than one client. Read one client at a time: the same item number in two "
                     "clients is two items. Nothing was counted.")
moves, read_notes = sap_movements(lines, headers=heads, debit=DEBIT, posting_date=POSTING_DATE)
stock = sap_stock(stock_rows)
prices = sap_prices(price_rows)
if PLANTS:
    moves = [m for m in moves if m["plant"] in PLANTS]
    stock = {k: v for k, v in stock.items() if k[1] in PLANTS}
if STOCK_FROM == "movements":
    stock = {}
    for m in moves:
        stock[(m["material"], m["plant"])] = stock.get((m["material"], m["plant"]), 0.0) + (m["quantity"] if m["adds"] else -m["quantity"])
    print("STOCK_FROM = 'movements': the stock is the sum of the movements read. It is the stock only when the history is complete.")
elif moves and not any(abs(v) > EPS for v in stock.values()):
    raise ValueError(f"{P['tables']['stock']} holds no stock in any row. In SAP S/4HANA the stock is calculated from the material documents "
                     "when the system reads the table, so a copy may hold none. Set STOCK_FROM = 'movements' in the first cell if the "
                     "movements read are the whole history. Nothing was counted.")
print(len(moves), "goods movements,", len(stock), "items and plants in the stock table,", len(prices), "items and valuation areas with a valuation row")'''

RUN = '''# Count, and say what was found. Every sentence below is printed by the code above; nothing is estimated.
import datetime as _dt

today = as_date(AS_OF) or _dt.date.today()
rows, notes = build(moves, stock, prices, today, expected=tuple(EXPECTED_STILL), transfers=tuple(TRANSFER_TYPES), scrap=tuple(SCRAP_TYPES),
                    reversal_of=dict(CANCELS), still_days=DAYS_STILL, new_days=DAYS_NEW, area_of=dict(VALUATION_AREA_OF))
notes.update(read_notes)
R = report(rows, notes, today)
print("Movement types found, and how each was read (lines):")
for movement_type, kinds in notes["types"].items():
    print("  ", movement_type or "(none)", ", ".join(f"{k} {n}" for k, n in kinds.items()))
for sentence in said(R):
    print("-", sentence)
COLUMNS = ["plant", "material", "stock", "value", "days_since_use", "at_least_days", "last_use", "last_movement", "last_movement_kind"]
print()
print("Lying still, per plant, the highest value first. The rule:", RULE.replace("180", str(DAYS_STILL)))
show(R["still"][:50], COLUMNS)
print("Beside it, the simple list:", SIMPLE.replace("180", str(DAYS_STILL)))
show(R["simple"][:50], ["plant", "material", "stock", "value", "last_movement", "status"])
if R["hidden"]:
    print("Not used for", DAYS_STILL, "days, and not on the simple list because something else moved them:")
    show(R["hidden"][:50], COLUMNS)
if R["expected"]:
    print("On your list of items that should lie still:")
    show(R["expected"], COLUMNS)
if R["new"]:
    print("New, not yet had time to move:")
    show(R["new"], ["plant", "material", "stock", "value", "first_movement"])
print("Values are added per plant only: two plants can be valued in two currencies.")
show(R["plants"], ["plant", "items", "value", "still_items", "still_value", "still_share", "simple_items", "simple_value", "hidden_items",
                   "hidden_value", "new_items", "expected_items", "no_price_items"])'''

WRITE_ROWS = '''

item_rows = [(str(today), r["plant"], r["material"], r["status"], _f(r["stock"]), _f(r["price"]), _f(r["value"]), _s(r["last_use"]),
              None if r["days_since_use"] is None else int(r["days_since_use"]), None if r["at_least_days"] is None else int(r["at_least_days"]),
              _s(r["last_movement"]), r["last_movement_kind"], bool(r["simple_still"]), bool(r["history_explains_stock"]), r["price_note"])
             for r in R["rows"]]
plant_rows = [(str(today), p["plant"], int(p["items"]), _f(p["value"]), int(p["still_items"]), _f(p["still_value"]), _f(p["still_share"]),
               int(p["simple_items"]), _f(p["simple_value"]), int(p["hidden_items"]), _f(p["hidden_value"]), int(p["new_items"]),
               int(p["expected_items"]), int(p["no_price_items"])) for p in R["plants"]]
if not WRITE_OUTPUT:
    print("WRITE_OUTPUT = False: nothing was written")
else:
    write({items}, item_rows,
          "as_of string, plant string, material string, status string, stock double, price double, value double, last_use string, "
          "days_since_use int, at_least_days int, last_movement string, last_movement_kind string, on_simple_list boolean, "
          "history_explains_stock boolean, price_note string")
    write({plants}, plant_rows,
          "as_of string, plant string, items int, value double, still_items int, still_value double, still_share double, "
          "simple_items int, simple_value double, hidden_items int, hidden_value double, new_items int, expected_items int, "
          "no_price_items int")'''

MEASURE = '''# Measure it yourself, before and after. Note these numbers today. In three months run the notebook again and compare.
for p in R["plants"]:
    share = "" if p["still_share"] is None else f" ({p['still_share']:.0%} of the plant's stock value)"
    print(f"Plant {p['plant']}: {p['still_items']} items lie still, valued at {p['still_value']:,.0f}{share}.")
print("""Other things change these numbers too: a price that was changed, a stock count, a large receipt, the season, and the
list growing by itself as the days pass. So a change after three months is not proof that what you did caused it.
The fair test: write down the items you decided about today, and in three months read what happened to those items
and to the items on the list that nobody decided about.""")
print(MONDAY)'''


def spec(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    return N.spec(find(plan), info, output_schema, ANALYSIS, QUESTION,
                  f"SAP's inventory tables (MATDOC or MSEG with MKPF, MARD, and MBEW for the value), which Krusgraph knows only with {MODULES} on")


def cells(s: dict) -> list[tuple[str, str]]:
    write = N.write_cell(s, WRITE_ROWS, items=OUTPUT[0], plants=OUTPUT[1])
    return [("markdown", _intro(s)), ("parameters", _params(s)), ("code", CORE), ("code", f"NEEDED = {NEEDED!r}\n" + READ), ("code", RUN),
            ("code", write), ("code", f"MONDAY = {N.py(MONDAY)}\n" + MEASURE)]


def notebook_source(s: dict) -> str:
    return N.source_text(s, cells(s))


STEPS = ("read each table once; nothing is joined in SQL, so no stock is repeated by its movements",
         "each movement is read by its movement type and direction: receipt, use, transfer, scrapping or cancellation; the notebook prints how",
         "a cancelled issue is not a use; an item that came from another plant brings its last use along",
         "per item and plant with stock: the stock, its value by the price and price unit, and the days since the last use",
         "the simple list beside it (no movement of any kind), and which items only the rule names",
         "new items and the items you said should lie still are shown apart; numbers to note today and compare in three months")


def draft(plan, info: dict, output_schema: str = "krusgraph_analysis") -> dict:
    s = spec(plan, info, output_schema)
    return N.answer(s, cells(s), OUTPUT, STEPS, MONDAY)
