# What lies still in the warehouse? The counting, in plain Python (no Spark, no pandas, no model), so the same functions
# run anywhere: Krusgraph's tests run this very text on invented rows, and the notebook holds it as one cell.
#
# Three lists go in: the goods movements, the stock per item and plant, and a price per item and valuation area. Out
# comes one row per item and plant that has stock: how much, what it is valued at, and how many days ago it was last
# used. A transfer, a cancelled issue, a scrapping and a receipt are movements, and none of them is use.
import datetime as _dt
from collections import defaultdict

STILL_DAYS = 180         # no use for this many days: the item lies still
NEW_DAYS = 90            # first seen less than this many days ago: new, it has not had time to move
EPS = 1e-6               # quantities closer than this are the same quantity
STOCK_COLUMNS = ("LABST", "INSME", "SPEME", "EINME", "UMLME", "RETME")
# Movement types by what they are, from SAP's list of movement types (see the docs page's Sources). Yours may differ:
# the notebook prints every movement type it finds and how it read it, and these lists are in the first cell.
RECEIPTS = ("101", "501", "531", "561")
TRANSFERS = ("301", "311", "321", "323", "325", "343", "349", "351", "541")
SCRAP = ("551", "555")
REVERSAL_OF = {"102": "101", "202": "201", "222": "221", "262": "261", "302": "301", "312": "311", "322": "321", "324": "323",
               "326": "325", "344": "343", "350": "349", "352": "351", "502": "501", "532": "531", "542": "541", "552": "551",
               "556": "555", "562": "561"}
RULE = ("An item lies still when it has stock and has not been used for 180 days. Use is a movement that takes from stock and "
        "is not a transfer, a scrapping or a cancellation, and a use that was cancelled is not a use.")
SIMPLE = "An item lies still when it has stock and no goods movement of any kind for 180 days."


# ---- small helpers
def as_date(v):
    """A date from a date, a datetime, '2026-10-31' or SAP's '20261031'. SAP's empty date (00000000) is no date."""
    if v is None:
        return None
    if isinstance(v, _dt.datetime):
        return v.date()
    if isinstance(v, _dt.date):
        return v
    s = str(v).strip()[:10].replace("-", "")
    if len(s) != 8 or not s.isdigit() or s[:2] not in ("19", "20"):
        return None
    try:
        return _dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def number(v):
    try:
        return float(v) if v is not None and str(v).strip() != "" else 0.0
    except (TypeError, ValueError):
        return 0.0


def text(v):
    return "" if v is None else str(v).strip()


def movement(material, plant, date, quantity, adds, type="", cancelled=None, reversal=None):
    """One goods movement. `quantity` is positive and in the item's base unit; `adds` says whether it adds to stock.
    `cancelled` and `reversal` are True or False where the table says so, and None where it does not."""
    return {"material": text(material), "plant": text(plant), "date": as_date(date), "quantity": abs(number(quantity)), "adds": bool(adds),
            "type": text(type), "cancelled": cancelled, "reversal": reversal}


# ---- SAP's tables, row by row as the notebook reads them
def sap_movements(rows, headers=None, debit="S", posting_date="BUDAT"):
    """(movements, notes) from MATDOC rows, or from MSEG rows with MKPF's rows as `headers` for the posting date.

    A MATDOC row whose RECORD_TYPE is not MDOC is not a document line and is left out. MENGE has no sign; SHKZG has."""
    notes = defaultdict(int)
    dates = {}
    for h in headers or ():
        dates[(text(h.get("client")), text(h.get("MBLNR")), text(h.get("MJAHR")))] = h.get(posting_date)
    out = []
    for r in rows:
        if text(r.get("RECORD_TYPE")) not in ("", "MDOC"):
            notes["not_document_lines"] += 1
            continue
        day = r.get(posting_date)
        if headers is not None:
            day = dates.get((text(r.get("client")), text(r.get("MBLNR")), text(r.get("MJAHR"))))
        if as_date(day) is None:
            notes["no_date"] += 1
            continue
        if not text(r.get("MATNR")):
            notes["no_material"] += 1
            continue
        flags = "CANCELLED" in r or "REVERSAL_MOVEMENT" in r
        out.append(movement(r.get("MATNR"), r.get("WERKS"), day, r.get("MENGE"), text(r.get("SHKZG")) == debit, r.get("BWART"),
                            bool(text(r.get("CANCELLED"))) if flags else None, bool(text(r.get("REVERSAL_MOVEMENT"))) if flags else None))
    return out, dict(notes)


def sap_stock(rows, columns=STOCK_COLUMNS):
    """{(item, plant): stock} from MARD: the stock columns added over the storage locations. A level, never added over dates."""
    out = defaultdict(float)
    for r in rows:
        out[(text(r.get("MATNR")), text(r.get("WERKS")))] += sum(number(r.get(c)) for c in columns)
    return dict(out)


def sap_prices(rows):
    """{(item, valuation area): price of one base unit, or None with the reason} from MBEW.

    The price is the standard price (price control S) or the moving average price (V), divided by the price unit. An
    item with several valuation types has several rows: the row without a valuation type is used, and with none the
    price is unknown."""
    by = defaultdict(list)
    for r in rows:
        by[(text(r.get("MATNR")), text(r.get("BWKEY")))].append(r)
    out = {}
    for key, group in by.items():
        r = group[0] if len(group) == 1 else next((g for g in group if not text(g.get("BWTAR"))), None)
        if r is None:
            out[key] = (None, "several valuation types and no row for the whole item")
            continue
        unit = number(r.get("PEINH")) or 1.0
        control = text(r.get("VPRSV")).upper()
        if control == "S":
            price = number(r.get("STPRS")) / unit
        elif control == "V":
            price = number(r.get("VERPR")) / unit
        elif number(r.get("LBKUM")) > EPS:
            price = number(r.get("SALK3")) / number(r.get("LBKUM"))
        else:
            out[key] = (None, "no price control and no valuated stock")
            continue
        out[key] = (price, "")
    return out


# ---- the counting
def kind(m, transfers=TRANSFERS, scrap=SCRAP, reversal_of=None):
    """What a movement is: 'reversal', 'transfer', 'scrap', 'receipt' or 'use'. A type the lists do not name is read by
    its direction: adding to stock is a receipt, taking from it is use."""
    reversal_of = REVERSAL_OF if reversal_of is None else reversal_of
    if m["reversal"] or m["type"] in reversal_of:
        return "reversal"
    if m["type"] in transfers:
        return "transfer"
    if m["type"] in scrap:
        return "scrap"
    return "receipt" if m["adds"] else "use"


def build(moves, stock, prices, today, expected=(), transfers=TRANSFERS, scrap=SCRAP, reversal_of=None, still_days=STILL_DAYS,
          new_days=NEW_DAYS, area_of=None):
    """(rows, notes): one row per item and plant with stock.

    expected: items that should lie still (spare parts kept for a breakdown); they are shown apart.
    area_of: {plant: valuation area}; a plant that is not in it is its own valuation area."""
    reversal_of = REVERSAL_OF if reversal_of is None else reversal_of
    notes, types = defaultdict(int), defaultdict(lambda: defaultdict(int))
    expected = {text(e) for e in expected}
    by = defaultdict(list)
    for m in moves:
        if m["date"] is None or m["date"] > today:
            notes["after_today"] += 1
            continue
        m = dict(m, kind=kind(m, transfers, scrap, reversal_of))
        types[m["type"]][m["kind"]] += 1
        by[(m["material"], m["plant"])].append(m)
    start = min((m["date"] for ms in by.values() for m in ms), default=None)
    history_days = (today - start).days if start else 0
    seen = {}
    for key, ms in by.items():
        ms.sort(key=lambda m: (m["date"], m["kind"] == "reversal"))
        for n, m in enumerate(ms):                                   # a cancelled use is not a use
            if m["kind"] != "reversal" or m["cancelled"] is not None:
                continue                                             # the table says itself which lines were cancelled
            original = reversal_of.get(m["type"])
            earlier = [o for o in ms[:n] if o["type"] == original and not o.get("undone")]
            hit = next((o for o in reversed(earlier) if abs(o["quantity"] - m["quantity"]) <= EPS), earlier[-1] if earlier else None)
            if hit is None:
                notes["reversals_without_original"] += 1
            else:
                hit["undone"] = True
        used = [m for m in ms if m["kind"] == "use" and not m.get("undone") and not m["cancelled"]]
        notes["cancelled_uses"] += sum(1 for m in ms if m["kind"] == "use" and (m.get("undone") or m["cancelled"]))
        seen[key] = {"first": ms[0]["date"], "first_kind": ms[0]["kind"], "last": ms[-1]["date"], "last_kind": ms[-1]["kind"],
                     "last_use": max((m["date"] for m in used), default=None), "uses": len(used),
                     "balance": sum(m["quantity"] if m["adds"] else -m["quantity"] for m in ms)}
    elsewhere = defaultdict(list)                                    # an item that came from another plant brings its last use along
    for (material, _), s in seen.items():
        if s["last_use"]:
            elsewhere[material].append(s["last_use"])
    rows = []
    for (material, plant), quantity in sorted(stock.items()):
        if quantity < -EPS:
            notes["negative_stock"] += 1
            continue
        if quantity <= EPS:
            notes["no_stock"] += 1
            continue
        s = seen.get((material, plant))
        last_use = s["last_use"] if s else None
        moved_in = bool(s) and s["first_kind"] == "transfer" and s["first"] > start
        if moved_in and last_use is None:
            last_use = max(elsewhere.get(material, ()), default=None)
        notes["moved_in"] += moved_in
        days = (today - last_use).days if last_use else None
        since_any = (today - s["last"]).days if s else None
        if material in expected:
            status = "expected to lie still"
        elif s and not moved_in and s["first"] > start and (today - s["first"]).days < new_days:
            status = "new"
        elif days is not None:
            status = "still" if days >= still_days else "in use"
        else:
            status = "still" if history_days >= still_days else "cannot say"
        price, why = prices.get((material, (area_of or {}).get(plant, plant)), (None, "no valuation row for this item and plant"))
        if price is None:
            notes["no_price"] += 1
        unexplained = abs((s["balance"] if s else 0.0) - quantity) > EPS
        notes["stock_not_explained"] += unexplained
        rows.append({"material": material, "plant": plant, "stock": quantity, "price": price, "value": None if price is None else quantity * price,
                     "price_note": why, "status": status, "last_use": last_use, "days_since_use": days,
                     "at_least_days": history_days if days is None else None, "never_used_in_history": last_use is None,
                     "last_movement": s["last"] if s else None, "last_movement_kind": s["last_kind"] if s else "",
                     "first_movement": s["first"] if s else None,
                     "simple_still": (since_any if since_any is not None else history_days) >= still_days,
                     "history_explains_stock": not unexplained})
    notes["movements_without_stock"] = sum(1 for k in seen if stock.get(k, 0.0) <= EPS)
    notes = dict(notes, history_from=start, history_days=history_days, still_days=still_days, new_days=new_days,
                 types={t: dict(k) for t, k in sorted(types.items())})
    return rows, notes


def _sum(rows):
    return sum(r["value"] or 0.0 for r in rows)


def report(rows, notes, today):
    """Per plant: what has stock, what lies still by the rule and by the simple list. Values are added per plant only:
    two plants can be valued in two currencies."""
    plants = []
    for plant in sorted({r["plant"] for r in rows}):
        mine = [r for r in rows if r["plant"] == plant]
        still = [r for r in mine if r["status"] == "still"]
        simple = [r for r in mine if r["simple_still"]]
        hidden = [r for r in still if not r["simple_still"]]
        total = _sum(mine)
        plants.append({"plant": plant, "items": len(mine), "value": total, "still_items": len(still), "still_value": _sum(still),
                       "still_share": _sum(still) / total if total > EPS else None,
                       "simple_items": len(simple), "simple_value": _sum(simple),
                       "hidden_items": len(hidden), "hidden_value": _sum(hidden),
                       "new_items": sum(r["status"] == "new" for r in mine), "expected_items": sum(r["status"] == "expected to lie still" for r in mine),
                       "expected_value": _sum([r for r in mine if r["status"] == "expected to lie still"]),
                       "no_price_items": sum(r["price"] is None for r in mine)})
    order = lambda r: (r["plant"], -(r["value"] if r["value"] is not None else -1.0), r["material"])                  # noqa: E731
    still = sorted((r for r in rows if r["status"] == "still"), key=order)
    simple = sorted((r for r in rows if r["simple_still"]), key=order)
    hidden = [r for r in still if not r["simple_still"]]
    why = defaultdict(int)
    for r in hidden:
        why[r["last_movement_kind"]] += 1
    apart = [r for r in simple if r["status"] != "still"]
    return {"today": today, "notes": notes, "plants": plants, "rows": sorted(rows, key=order), "still": still, "simple": simple,
            "hidden": hidden, "hidden_by": dict(why), "simple_only": apart,
            "new": sorted((r for r in rows if r["status"] == "new"), key=order),
            "expected": sorted((r for r in rows if r["status"] == "expected to lie still"), key=order),
            "cannot_say": [r for r in rows if r["status"] == "cannot say"],
            "same_list": not hidden and not apart}


KIND_WORDS = {"transfer": "a transfer", "receipt": "a receipt", "reversal": "a cancellation", "scrap": "a scrapping", "use": "a use"}


def same_list_words(r):
    """One plain sentence: does the simple list name the same items as the rule?"""
    if r["same_list"]:
        return (f"The simple list names the same {len(r['still'])} items as the rule. The simple list is enough here; it is easier to "
                "explain.")
    out = f"The rule names {len(r['still'])} items and the simple list {len(r['simple'])}."
    if r["hidden"]:
        by = ", ".join(f"{KIND_WORDS.get(k, k)} for {n}" for k, n in sorted(r["hidden_by"].items(), key=lambda kv: (-kv[1], kv[0])))
        out += (f" {len(r['hidden'])} items have not been used for {r['notes']['still_days']} days and are not on the simple list, because "
                f"something else moved them since: the last movement was {by}.")
    if r["simple_only"]:
        out += (f" {len(r['simple_only'])} items on the simple list are set apart by the rule: they are on your list of items that should "
                "lie still.")
    return out


def said(r):
    """What the notebook says before its lists, in plain sentences."""
    n = r["notes"]
    out = []
    if n["history_from"] is None:
        return ["No goods movement was read. Nothing can be said about what lies still."]
    out.append(f"The goods movements read start on {n['history_from']}: {n['history_days']} days of history. An item with stock and no use "
               f"in that time has lain still for at least {n['history_days']} days; how much longer, the rows cannot say.")
    if n["history_days"] < n["still_days"]:
        out.append(f"That is less than {n['still_days']} days, so no item without a use can be called still. They are shown as 'cannot say'.")
    for key, words in (("not_document_lines", "Rows of the movement table that are not document lines (RECORD_TYPE is not MDOC), left out"),
                       ("no_date", "Movements without a posting date, left out"),
                       ("cancelled_uses", "Issues that were cancelled afterwards, which are not counted as use"),
                       ("reversals_without_original", "Cancellations whose original movement is not in the history read"),
                       ("stock_not_explained", "Items with a stock that the movements read do not add up to, so the history starts after their "
                                               "stock was built"),
                       ("moved_in", "Items that came into a plant by a transfer from another, which are not new: their last use in any "
                                    "plant counts"),
                       ("no_price", "Items with stock and no usable price, shown with the value unknown and not left out"),
                       ("negative_stock", "Items with a stock below zero, left out"),
                       ("no_stock", "Items without stock, left out because nothing lies there"),
                       ("after_today", "Movements dated after the day of reading, left out")):
        if n.get(key):
            out.append(f"{words}: {n[key]}.")
    if r["new"]:
        out.append(f"Items first seen less than {n['new_days']} days ago, shown apart as new because they have not had time to move: "
                   f"{len(r['new'])}.")
    if r["expected"]:
        out.append(f"Items on your list of items that should lie still (spare parts and the like), shown apart: {len(r['expected'])}.")
    if r["cannot_say"]:
        out.append(f"Items the history is too short to say anything about: {len(r['cannot_say'])}.")
    for p in r["plants"]:
        share = "" if p["still_share"] is None else f", {p['still_share']:.0%} of the plant's stock value"
        out.append(f"Plant {p['plant']}: {p['still_items']} of {p['items']} items with stock lie still, valued at {p['still_value']:,.0f}{share}. "
                   f"The simple list names {p['simple_items']} items valued at {p['simple_value']:,.0f}.")
    out.append(same_list_words(r))
    return out
